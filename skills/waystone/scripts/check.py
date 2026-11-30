"""Run the agreed local check. Keep the receipt even if the check fails."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
from threading import TIMEOUT_MAX
import time

from listener import listening

DEFAULT_TIMEOUT_SECONDS = 300  # Hang guard only; checks can declare a longer deadline.


def valid_timeout(seconds):
    return type(seconds) is int and 0 < seconds <= TIMEOUT_MAX


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task")
    parser.add_argument("--profile", required=True, type=Path)
    parser.add_argument("--brief", required=True, type=Path)
    parser.add_argument("--evidence-dir", required=True, type=Path)
    args = parser.parse_args()
    with listening(args.profile) as (command, project):
        return run_check(args, command, project)


def run_check(args, command, project):

    def ws(*argv):
        reply = subprocess.run([*command, *argv],
                               stdout=subprocess.PIPE, text=True)
        if reply.returncode:
            sys.exit(reply.stdout or reply.returncode)
        return json.loads(reply.stdout)

    task = ws("task", "show", args.task, "--brief", args.brief)
    if task["result_pointer"] is not None:
        sys.exit("Task already has a close pointer. Read it with task show and task verify.")
    brief = json.loads(task["brief"])
    timeout = brief.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS)
    if not valid_timeout(timeout):
        sys.exit("timeout_seconds must be a positive whole number within the platform wait limit.")
    argv = brief.get("argv")
    if not (isinstance(brief.get("goal"), str) and brief["goal"].strip()
            and isinstance(argv, list) and argv and argv[0]
            and all(isinstance(a, str) and "\0" not in a for a in argv)):
        sys.exit("The Task brief needs a goal and a non-empty command argument list.")
    if not project.get("folder"):
        sys.exit("The selected Project has no recorded folder.")
    args.evidence_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    attempt = Path(tempfile.mkdtemp(prefix="attempt-", dir=args.evidence_dir.resolve()))
    output = attempt / "output.log"
    started = datetime.datetime.now(datetime.timezone.utc).isoformat()
    clock = time.monotonic()
    timed_out = False
    code = None
    with output.open("wb") as log:
        try:
            with subprocess.Popen(argv, cwd=project["folder"], stdout=log, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL, start_new_session=True) as child:
                try:
                    code = child.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()
        except OSError as error:
            log.write(str(error).encode())
    with output.open("rb") as log:
        output_digest = hashlib.file_digest(log, "sha256").hexdigest()
    receipt = attempt / "receipt.json"
    receipt.write_text(json.dumps({
        "project": project["project"], "job": task["job"], "task": args.task,
        "definition": task["definition"], "goal": brief["goal"], "folder": project["folder"],
        "argv": argv, "started": started, "elapsed_s": time.monotonic() - clock,
        "timeout_seconds": timeout, "timed_out": timed_out,
        "exit_code": code, "output": output.name, "output_sha256": output_digest,
    }, indent=2) + "\n")
    print(receipt, flush=True)
    if code != 0:
        return 1
    ws("task", "close", args.task, "--ref", receipt, "--file", receipt)
    result = ws("task", "verify", args.task, "--file", receipt)
    if result["status"] != "verified":
        sys.exit(f"Receipt verification returned {result['status']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
