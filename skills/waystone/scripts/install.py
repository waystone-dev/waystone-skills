"""Put this skill's release binaries in bin/, after checking everything against release.json.

release.json pins the release tarball's SHA-256, every skill file's SHA-256 and both binaries'.
This script checks that the skill files beside it are exactly the pinned ones, then that bin/
holds exactly the pinned binaries. When they don't, it downloads the tarball (or reads --from
FILE), checks it against the same pins and replaces bin/. It never builds from source and never
runs Cargo. Run it before using the skill; it does nothing when everything already matches.
"""
import argparse
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from urllib.parse import urlparse
import urllib.request

SKILL = Path(__file__).resolve().parents[1]
BINARIES = ("waystone", "waystone_service")
PREFIX = "waystone/"
LIMIT = 256 << 20
# Files a skill directory may hold beyond the release's skill files.
LOCAL = ("release.json", ".install.lock")
# bin is a symlink to one of these sibling directories, swapped in one rename, so the CLI and
# the service always change together.
PAIR = re.compile(r"\.bin-[0-9a-f]{16}")


class Refused(Exception):
    pass


def digest(data):
    return hashlib.sha256(data).hexdigest()


def is_hex(value):
    return isinstance(value, str) and len(value) == 64 and set(value) <= set("0123456789abcdef")


def load_release():
    path = SKILL / "release.json"
    try:
        rel = json.loads(path.read_text())
    except FileNotFoundError:
        raise Refused(f"{path} is missing. Reinstall the skill: npx skills add waystone-dev/waystone-skills --skill waystone")
    pins = [rel.get("sha256"), *((rel.get("binaries") or {}).get(n) for n in BINARIES),
            *(rel.get("skill") or {}).values()]
    fields = ("tag", "version", "commit", "platform", "url")
    if (rel.get("schema") != "waystone.release/1" or not all(isinstance(rel.get(k), str) for k in fields)
            or not rel.get("skill") or not all(map(is_hex, pins))):
        raise Refused(f"{path} is not a waystone.release/1 record")
    return rel


def skill_problem(rel):
    """Why the files beside this script are not exactly the release's skill files, or None."""
    found = {}
    for path in sorted(SKILL.rglob("*")):
        name = path.relative_to(SKILL).as_posix()
        top = name.split("/")[0]
        if name in LOCAL or top == "bin" or PAIR.fullmatch(top) or top.startswith(".bin-new-") \
                or "__pycache__" in path.parts or path.is_dir():
            continue
        found[name] = digest(path.read_bytes()) if path.is_file() and not path.is_symlink() else "not a file"
    for name in sorted(found.keys() | rel["skill"].keys()):
        if found.get(name) != rel["skill"].get(name):
            what = "is missing" if name not in found else "is not part of" if name not in rel["skill"] else "differs from"
            return f"{SKILL / name} {what} release {rel['tag']}. Reinstall the skill for that release"
    return None


def binaries_current(rel):
    """bin is our symlink to a pair directory holding exactly the two pinned executables."""
    link = SKILL / "bin"
    if not link.is_symlink() or not PAIR.fullmatch(os.readlink(link)):
        return False
    pair = SKILL / os.readlink(link)
    if pair.is_symlink() or not pair.is_dir() or sorted(os.listdir(pair)) != sorted(BINARIES):
        return False
    for name in BINARIES:
        path = pair / name
        if path.is_symlink() or not path.is_file() or not os.access(path, os.X_OK):
            return False
        if digest(path.read_bytes()) != rel["binaries"][name]:
            return False
    return True


def problem():
    """Why this skill is not ready to use, or None. Used by the other scripts before they run."""
    try:
        rel = load_release()
    except (Refused, ValueError) as error:
        return str(error)
    return skill_problem(rel) or (None if binaries_current(rel) else
                                  f"{SKILL / 'bin'} does not hold release {rel['tag']}. Run python3 {SKILL / 'scripts/install.py'}")


def check_platform(rel):
    system, machine = platform.system(), platform.machine().lower()
    if (system, machine) not in {("Linux", "x86_64"), ("Linux", "amd64")}:
        raise Refused(f"release {rel['tag']} is for {rel['platform']}; this machine is {system} {machine}")


def fetch(rel, source):
    if source:
        data = Path(source).read_bytes()
    else:
        url = os.environ.get("WAYSTONE_RELEASE_URL") or rel["url"]
        parsed = urlparse(url)
        if parsed.scheme != "https" and not (parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost")):
            raise Refused(f"refusing to download over {parsed.scheme or 'no scheme'}: {url}")
        request = urllib.request.Request(url, headers={"User-Agent": "waystone-skill-installer"})
        with urllib.request.urlopen(request, timeout=300) as reply:
            data = reply.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise Refused(f"{url} is larger than {LIMIT} bytes")
    if digest(data) != rel["sha256"]:
        raise Refused(f"the tarball's SHA-256 is {digest(data)}, but release.json pins {rel['sha256']}")
    return data


def unpack(data, rel):
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for member in tar.getmembers():
            parts = member.name.split("/")
            if member.isdir():
                continue
            if not member.isreg() or not member.name.startswith(PREFIX) or ".." in parts or "" in parts:
                raise Refused(f"unexpected tarball entry {member.name!r}")
            files[member.name[len(PREFIX):]] = tar.extractfile(member).read()
    skill = {n: digest(c) for n, c in files.items() if not n.startswith("bin/")}
    if skill != rel["skill"]:
        raise Refused(f"the tarball's skill files are not the ones release.json pins for {rel['tag']}")
    binaries = {}
    for name in BINARIES:
        content = files.get("bin/" + name)
        if content is None or digest(content) != rel["binaries"][name]:
            raise Refused(f"bin/{name} in the tarball does not match release.json")
        binaries[name] = content
    return binaries


def place(binaries, rel, pinned):
    """Write the pair into a new directory, check it runs, then point bin at it in one rename."""
    stage = Path(tempfile.mkdtemp(prefix=".bin-new-", dir=SKILL))
    try:
        for name, content in binaries.items():
            (stage / name).write_bytes(content)
            (stage / name).chmod(0o755)
        version = subprocess.run([stage / "waystone", "--version"], capture_output=True, text=True, timeout=30)
        if version.returncode != 0 or version.stdout.strip() != f"waystone {rel['version']}":
            raise Refused(f"the downloaded waystone did not run here: {(version.stderr or version.stdout).strip()}")
        pair = ".bin-" + digest("".join(rel["binaries"][n] for n in BINARIES).encode())[:16]
        shutil.rmtree(SKILL / pair, ignore_errors=True)
        stage.rename(SKILL / pair)
        link = SKILL / f".bin-link-{os.getpid()}"
        link.unlink(missing_ok=True)
        link.symlink_to(pair)
        if (SKILL / "bin").is_dir() and not (SKILL / "bin").is_symlink():
            shutil.rmtree(SKILL / "bin")  # a plain bin/ from an older layout or another tool
        os.replace(link, SKILL / "bin")
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    # Old pairs and stages left by an interrupted run.
    for old in SKILL.glob(".bin-*"):
        if old.name != os.readlink(SKILL / "bin") and old.is_dir() and not old.is_symlink():
            shutil.rmtree(old, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from", dest="source", type=Path, help="install from this local tarball instead")
    args = parser.parse_args()
    try:
        with open(SKILL / ".install.lock", "a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            pinned = (SKILL / "release.json").read_bytes() if (SKILL / "release.json").is_file() else b""
            rel = load_release()
            check_platform(rel)
            mismatch = skill_problem(rel)
            if mismatch:
                raise Refused(mismatch)
            already = binaries_current(rel)
            if not already:
                place(unpack(fetch(rel, args.source), rel), rel, pinned)
            if (SKILL / "release.json").read_bytes() != pinned:
                raise Refused("release.json changed while installing; run the installer again")
            if not binaries_current(rel):
                raise Refused(f"{SKILL / 'bin'} does not hold the pinned binaries after installing")
    except (Refused, OSError, ValueError, tarfile.TarError, subprocess.SubprocessError) as error:
        sys.exit(f"install.py refused: {error}")
    print(json.dumps(dict(installed=rel["tag"], commit=rel["commit"], bin=str(SKILL / "bin"),
                          binaries=rel["binaries"], already_installed=already)))


if __name__ == "__main__":
    main()
