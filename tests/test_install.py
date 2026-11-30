"""The installer installs exactly the release's binaries, and never a local build.

Each hostile setup below is one way a local Rust setup shipped stale or foreign code when the
old installer built from a checkout (install-fresh VERDICT-1 to VERDICT-4). Here each one is
present and loaded with a foreign `waystone`; the installer must still install the release's
bytes, and cargo, rustc and rustup must never be called.
"""
import gzip
import hashlib
import http.server
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest

REPO = Path(__file__).resolve().parents[1]
# In waystone-skills the skill is skills/waystone; in the waystone source it is harness/onboarding/waystone.
SKILL = next(p for p in (REPO / "skills/waystone", REPO.parents[1] / "onboarding/waystone") if p.is_dir())
VERSION = "0.0.0-test"
TAG = "linux/0.0.0-test.1"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def program(marker):
    return f'#!/bin/sh\n# {marker}\necho "waystone {VERSION}"\n'.encode()


def tarball(files):
    raw = io.BytesIO()
    with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz, tarfile.open(fileobj=gz, mode="w") as tar:
        for name, data in sorted(files.items()):
            info = tarfile.TarInfo("waystone/" + name)
            info.size, info.mode = len(data), 0o755 if name.startswith("bin/") else 0o644
            tar.addfile(info, io.BytesIO(data))
    return raw.getvalue()


class Server(http.server.ThreadingHTTPServer):
    """Serves /releases/<tag>/<file> as a redirect to /download/..., as getwaystone.dev does to GitHub."""

    def __init__(self, assets):
        self.assets, self.downloads = assets, 0
        super().__init__(("127.0.0.1", 0), Handler)


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/releases/"):
            self.send_response(302)
            self.send_header("Location", "/download/" + self.path.removeprefix("/releases/"))
            self.end_headers()
            return
        data = self.server.assets.get(self.path.removeprefix("/download/"))
        if data is None:
            self.send_error(404)
            return
        self.server.downloads += 1
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class Release:
    """A release built from this repository's skill with stand-in binaries, served over HTTP."""

    def __init__(self, root, marker="the release's"):
        self.root = root
        self.files = {p.relative_to(SKILL).as_posix(): p.read_bytes() for p in sorted(SKILL.rglob("*"))
                      if p.is_file() and p.name not in ("release.json", ".install.lock")
                      and "__pycache__" not in p.parts
                      and not p.relative_to(SKILL).parts[0].startswith(("bin", ".bin-"))}
        self.files["bin/waystone"] = program(f"{marker} waystone")
        self.files["bin/waystone_service"] = program(f"{marker} waystone_service")
        self.asset_name = "waystone-skill-linux-0.0.0-test.1.tar.gz"
        self.data = tarball(self.files)
        self.record = dict(schema="waystone.release/1", tag=TAG, version=VERSION, commit="0" * 40,
                           platform="linux-x86_64", asset=self.asset_name,
                           url=f"https://getwaystone.dev/releases/{TAG}/{self.asset_name}", sha256=digest(self.data),
                           skill={n: digest(c) for n, c in self.files.items() if not n.startswith("bin/")},
                           binaries={n: digest(self.files["bin/" + n]) for n in ("waystone", "waystone_service")})
        self.server = Server({f"{TAG}/{self.asset_name}": self.data})
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/releases/{TAG}/{self.asset_name}"

    def install_skill(self, where):
        """Copy the skill as `npx skills add` does: scripts, SKILL.md, build.json, release.json; no bin/."""
        shutil.copytree(SKILL, where, symlinks=True, ignore=shutil.ignore_patterns(
            "bin", ".bin-*", "__pycache__", "release.json", ".install.lock"))
        (where / "release.json").write_text(json.dumps(self.record))
        return where


def foreign_checkout(root):
    """A Waystone checkout with its own build of the CLI, the build the old installer could ship."""
    checkout = root / "src" / "waystone"
    (checkout / "crates/waystone_client/src").mkdir(parents=True)
    (checkout / "Cargo.toml").write_text('[workspace]\nmembers = ["crates/*"]\n')
    (checkout / "crates/waystone_client/Cargo.toml").write_text(
        '[package]\nname = "waystone_client"\nversion = "0.3.0"\nedition = "2021"\n')
    (checkout / "crates/waystone_client/src/lib.rs").write_text('pub const PREFIX: &str = "other-checkout-";\n')
    for sub in ("target/release/deps", "build-dir/release/deps"):
        (checkout / sub).mkdir(parents=True)
        (checkout / sub / "libwaystone_client-0123456789abcdef.rlib").write_bytes(b"other-checkout- library")
    for sub in ("target/release", "build-dir/release", "crates/target/release"):
        (checkout / sub).mkdir(parents=True, exist_ok=True)
        for name in ("waystone", "waystone_service"):
            (checkout / sub / name).write_bytes(program("other-checkout- build"))
            (checkout / sub / name).chmod(0o755)
    return checkout


class Installer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.release = Release(self.root / "release")
        self.addCleanup(self.release.server.server_close)
        self.addCleanup(self.release.server.shutdown)
        self.home = self.root / "home"
        self.home.mkdir()
        shims = self.root / "shims"
        shims.mkdir()
        self.calls = self.root / "build-tool-calls.log"
        for name in ("cargo", "rustc", "rustup"):
            (shims / name).write_text(f'#!/bin/sh\necho "{name} $*" >> "{self.calls}"\nexit 97\n')
            (shims / name).chmod(0o755)
        self.env = dict(HOME=str(self.home), PATH=f"{shims}:/usr/local/bin:/usr/bin:/bin", LANG="C.UTF-8",
                        WAYSTONE_RELEASE_URL=self.release.url)

    def problem(self, skill):
        """What the skill's other scripts see before they run (listener.require_binary)."""
        code = "import json, sys; sys.path.insert(0, sys.argv[1]); import install; print(json.dumps(install.problem()))"
        run = subprocess.run([sys.executable, "-I", "-c", code, skill / "scripts"], env=self.env,
                             capture_output=True, text=True, check=True)
        return json.loads(run.stdout)

    def install(self, skill, cwd=None, expected=0, env=(), args=()):
        run = subprocess.run([sys.executable, "-I", skill / "scripts/install.py", *args], cwd=cwd or self.root,
                             env={**self.env, **dict(env)}, capture_output=True, text=True, timeout=120)
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        return json.loads(run.stdout) if expected == 0 else run.stderr

    def assert_release_binaries(self, skill):
        for name in ("waystone", "waystone_service"):
            data = (skill / "bin" / name).read_bytes()
            self.assertEqual(digest(data), self.release.record["binaries"][name])
            self.assertNotIn(b"other-checkout-", data)
        self.assertFalse(self.calls.exists(), self.calls.read_text() if self.calls.exists() else "")

    # The four install-fresh fixtures, each with a foreign build where Cargo would have looked.

    def test_verdict_1_shared_cargo_target_holds_another_checkouts_build(self):
        checkout = foreign_checkout(self.root)
        skill = self.release.install_skill(checkout / ".agents/skills/waystone")
        self.install(skill, cwd=checkout, env=dict(CARGO_TARGET_DIR=str(checkout / "target")))
        self.assert_release_binaries(skill)

    def test_verdict_1_inherited_build_root_points_at_an_older_checkout(self):
        checkout = foreign_checkout(self.root)
        skill = self.release.install_skill(self.root / "project/.claude/skills/waystone")
        self.install(skill, env=dict(WAYSTONE_BUILD_ROOT=str(checkout)))
        self.assert_release_binaries(skill)

    def test_verdict_2_and_3_shared_build_dir_caches_another_checkouts_library(self):
        checkout = foreign_checkout(self.root)
        skill = self.release.install_skill(self.root / "project/.agents/skills/waystone")
        self.install(skill, cwd=checkout, env=dict(CARGO_BUILD_BUILD_DIR=str(checkout / "build-dir"),
                                                   CARGO_TARGET_DIR=str(checkout / "target")))
        self.assert_release_binaries(skill)

    def test_verdict_4_home_cargo_config_paths_override(self):
        checkout = foreign_checkout(self.root)
        (self.home / ".cargo").mkdir()
        (self.home / ".cargo/config.toml").write_text(
            f'paths = ["{checkout / "crates/waystone_client"}"]\n[build]\ntarget-dir = "{checkout / "target"}"\n')
        clone = self.home / "src/waystone"
        clone.mkdir(parents=True)
        (clone / "Cargo.toml").write_text('[workspace]\nmembers = []\n')
        skill = self.release.install_skill(clone / ".claude/skills/waystone")
        self.install(skill, cwd=clone)
        self.assert_release_binaries(skill)

    # The rest of the installer's contract.

    def test_npx_layout_symlink_installs_into_the_real_skill_directory(self):
        project = self.root / "project"
        real = self.release.install_skill(project / ".agents/skills/waystone")
        (project / ".claude/skills").mkdir(parents=True)
        (project / ".claude/skills/waystone").symlink_to("../../.agents/skills/waystone")
        result = self.install(project / ".claude/skills/waystone")
        self.assertEqual(result["bin"], str(real.resolve() / "bin"))
        self.assert_release_binaries(real)

    def test_second_run_downloads_nothing(self):
        skill = self.release.install_skill(self.root / "skill")
        self.assertFalse(self.install(skill)["already_installed"])
        self.assertTrue(self.install(skill)["already_installed"])
        self.assertEqual(self.release.server.downloads, 1)

    def test_stale_bin_is_replaced_with_the_release(self):
        skill = self.release.install_skill(self.root / "skill")
        (skill / "bin").mkdir()
        for name in ("waystone", "waystone_service"):
            (skill / "bin" / name).write_bytes(program("other-checkout- build"))
        self.install(skill)
        self.assert_release_binaries(skill)

    def test_checksum_mismatch_installs_nothing(self):
        skill = self.release.install_skill(self.root / "skill")
        record = json.loads((skill / "release.json").read_text())
        record["sha256"] = "f" * 64
        (skill / "release.json").write_text(json.dumps(record))
        self.assertIn("SHA-256", self.install(skill, expected=1))
        self.assertFalse((skill / "bin").exists())

    def test_skill_files_that_differ_from_the_release_are_refused(self):
        skill = self.release.install_skill(self.root / "skill")
        (skill / "scripts/start.py").write_text("# edited\n")
        self.assertIn("differs from release", self.install(skill, expected=1))
        self.assertFalse((skill / "bin").exists())

    def test_edited_skill_beside_genuine_binaries_is_refused(self):
        skill = self.release.install_skill(self.root / "skill")
        self.install(skill)
        (skill / "scripts/start.py").write_text("# edited\n")
        self.assertIn("differs from release", self.install(skill, expected=1))
        self.assertIn("differs from release", self.problem(skill))

    def test_extra_or_missing_skill_files_are_refused(self):
        skill = self.release.install_skill(self.root / "skill")
        (skill / "scripts/extra.py").write_text("print('extra')\n")
        self.assertIn("is not part of", self.install(skill, expected=1))
        (skill / "scripts/extra.py").unlink()
        (skill / "scripts/recent.py").unlink()
        self.assertIn("is missing", self.install(skill, expected=1))

    def test_symlinked_bin_is_replaced_with_a_real_directory(self):
        elsewhere = self.root / "elsewhere"
        elsewhere.mkdir()
        for name in ("waystone", "waystone_service"):
            (elsewhere / name).write_bytes(self.release.files["bin/" + name])
            (elsewhere / name).chmod(0o755)
        skill = self.release.install_skill(self.root / "skill")
        (skill / "bin").symlink_to(elsewhere)
        self.assertIn("does not hold release", self.problem(skill))
        self.assertFalse(self.install(skill)["already_installed"])
        self.assertEqual(Path(os.readlink(skill / "bin")).parent, Path("."))
        self.assert_release_binaries(skill)
        self.assertEqual(len(list(elsewhere.iterdir())), 2)  # never written through

    def test_bin_holds_exactly_the_pinned_pair(self):
        skill = self.release.install_skill(self.root / "skill")
        self.install(skill)
        (skill / "bin" / "old-helper").write_text("#!/bin/sh\n")
        self.assertIn("does not hold release", self.problem(skill))
        self.assertFalse(self.install(skill)["already_installed"])
        self.assertEqual(sorted(p.name for p in (skill / "bin").iterdir()), ["waystone", "waystone_service"])
        self.assertEqual([p.name for p in skill.glob(".bin-*")], [os.readlink(skill / "bin")])

    def test_upgrade_swaps_both_binaries_at_once(self):
        skill = self.release.install_skill(self.root / "skill")
        self.install(skill)
        first = os.readlink(skill / "bin")
        newer = Release(self.root / "newer", marker="the newer release's")
        self.addCleanup(newer.server.server_close)
        self.addCleanup(newer.server.shutdown)
        (skill / "release.json").write_text(json.dumps(newer.record))
        self.install(skill, env=dict(WAYSTONE_RELEASE_URL=newer.url))
        self.assertNotEqual(os.readlink(skill / "bin"), first)
        for name in ("waystone", "waystone_service"):
            self.assertEqual(digest((skill / "bin" / name).read_bytes()), newer.record["binaries"][name])

    def test_cli_helpers_refuse_a_stale_bin(self):
        skill = self.release.install_skill(self.root / "skill")
        (skill / "bin").mkdir()
        for name in ("waystone", "waystone_service"):
            (skill / "bin" / name).write_bytes(program("an older release"))
            (skill / "bin" / name).chmod(0o755)
        run = subprocess.run([sys.executable, skill / "scripts/listener.py", "profile.json", "service", "status"],
                             env=self.env, capture_output=True, text=True)
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("does not hold release", run.stderr)

    def test_scripts_refuse_a_stale_bin_until_the_installer_runs(self):
        skill = self.release.install_skill(self.root / "skill")
        (skill / "bin").mkdir()
        for name in ("waystone", "waystone_service"):
            (skill / "bin" / name).write_bytes(program("an older release"))
            (skill / "bin" / name).chmod(0o755)
        self.assertIn("does not hold release", self.problem(skill))
        self.install(skill)
        self.assertIsNone(self.problem(skill))

    def test_binary_not_matching_its_pin_is_refused(self):
        skill = self.release.install_skill(self.root / "skill")
        record = json.loads((skill / "release.json").read_text())
        record["binaries"]["waystone_service"] = "0" * 64
        (skill / "release.json").write_text(json.dumps(record))
        self.assertIn("does not match", self.install(skill, expected=1))
        self.assertFalse((skill / "bin").exists())

    def test_tarball_entry_outside_the_skill_is_refused(self):
        evil = dict(self.release.files, **{"../escape": b"x"})
        data = tarball(evil)
        source = self.root / "evil.tar.gz"
        source.write_bytes(data)
        skill = self.release.install_skill(self.root / "skill")
        record = json.loads((skill / "release.json").read_text())
        record["sha256"] = digest(data)
        (skill / "release.json").write_text(json.dumps(record))
        self.assertIn("unexpected tarball entry", self.install(skill, expected=1, args=["--from", source]))
        self.assertFalse((self.root / "escape").exists())

    def test_plain_http_to_another_host_is_refused(self):
        skill = self.release.install_skill(self.root / "skill")
        self.assertIn("refusing to download over http",
                      self.install(skill, expected=1, env=dict(WAYSTONE_RELEASE_URL="http://example.com/x.tar.gz")))

    def test_local_tarball_is_checked_like_a_download(self):
        source = self.root / "local.tar.gz"
        source.write_bytes(self.release.data)
        skill = self.release.install_skill(self.root / "skill")
        self.install(skill, args=["--from", source])
        self.assert_release_binaries(skill)
        self.assertEqual(self.release.server.downloads, 0)

    def test_installer_never_starts_a_build_tool(self):
        source = (SKILL / "scripts/install.py").read_text()
        for word in ("cargo", "rustc", "rustup", "make", "git"):
            self.assertNotIn(f'"{word}"', source)


if __name__ == "__main__":
    unittest.main()
