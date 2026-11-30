"""Call the installed CLI, starting the profile's local listener for this call if needed."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import install

BINARY = Path(__file__).resolve().parents[1] / "bin" / "waystone"
# The CLI starts the service named here before its sibling: always the one installed with it.
os.environ["WAYSTONE_SERVICE_BIN"] = str(BINARY.with_name("waystone_service"))


def require_binary():
    """Refuse unless the skill files and bin/ are exactly the release that release.json pins."""
    problem = install.problem()
    if problem:
        sys.exit(problem)


@contextmanager
def listening(profile):
    require_binary()
    cmd = [BINARY, "--profile", profile, "--json"]
    status = [*cmd, "service", "status"]

    def probe():
        return subprocess.run(status, capture_output=True, text=True)

    first = probe()
    if first.returncode == 0:
        yield cmd, json.loads(first.stdout)
        return
    if json.loads(first.stdout)["error"]["code"] != "unavailable":
        raise RuntimeError(first.stdout)
    config = json.loads(Path(profile).read_text())
    # Never start a listener discovered by name alone. Use the store this profile addresses.
    store = Path(config["endpoint"]).parent
    child = subprocess.Popen([BINARY, "service", "run", "--store", store, "--name", config["listener"]],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=sys.stderr)
    try:
        for _ in range(100):
            result = probe()
            if result.returncode == 0:
                yield cmd, json.loads(result.stdout)
                return
            if child.poll() is not None:
                raise RuntimeError(f"listener exited {child.returncode}: {result.stdout}")
            time.sleep(.1)
        raise RuntimeError(f"listener readiness timed out: {result.stdout}")
    finally:
        if child.poll() is None:
            child.terminate()
            child.wait()


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit("Usage: python3 listener.py PROFILE WAYSTONE_COMMAND [ARGS ...]")
    with listening(sys.argv[1]) as (command, _):
        sys.exit(subprocess.run([*command, *sys.argv[2:]]).returncode)
