"""Materialize an agreed proposal using a dedicated local listener."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from check import DEFAULT_TIMEOUT_SECONDS, valid_timeout
from listener import BINARY, listening, require_binary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("project", "folder", "goal", "job", "task"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--timeout-seconds", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("check", nargs=argparse.REMAINDER, help="-- COMMAND ARG ...")
    args = parser.parse_args()
    require_binary()
    argv = args.check[1:] if args.check[:1] == ["--"] else args.check
    if not argv or not argv[0] or not args.goal.strip():
        parser.error("supply a goal and its verification command")
    if not valid_timeout(args.timeout_seconds):
        parser.error("--timeout-seconds must be a positive whole number within the platform wait limit")
    for key in ("project", "job", "task"):
        value = getattr(args, key)
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", value):
            parser.error(f"{key} needs a short identifier using letters, digits, dash or underscore")
    folder = Path(args.folder).resolve(strict=True)
    if not folder.is_dir():
        parser.error("folder must be an existing directory")
    state = Path(os.getenv("XDG_STATE_HOME", Path.home() / ".local/state"))
    session = state / "waystone/onboarding" / args.project
    session.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if session.exists():
        parser.exit(1, f"Setup exists at {session}. Read its receipts and resume the recorded step.\n")
    session.mkdir(mode=0o700)

    def ws(*command, profile=None):
        flags = ["--profile", profile] if profile else []
        result = subprocess.run([BINARY, "--json", *flags, *command], capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stdout or result.stderr)
        return json.loads(result.stdout)

    def save(name, data):
        path = session / name
        path.write_text(json.dumps(data, indent=2) + "\n")
        return path

    definition = {"goal": args.goal, "argv": argv, "timeout_seconds": args.timeout_seconds}
    brief = save("brief.json", definition)
    listener = args.project
    init = ws("service", "init", "--name", listener, "--project", args.project, "--folder", folder)
    profile = init["profiles"]["dispatch"]
    save("init.json", init)
    with listening(profile) as (_, status):
        if status.get("folder") != str(folder) or status["project"] != args.project:
            raise RuntimeError("Project read-back differs from the proposal")
        save("job.json", ws("job", "add", args.job, profile=profile))
        save("task.json", ws("task", "add", args.task, "--job", args.job, "--brief", brief, profile=profile))
        shown = ws("task", "show", args.task, "--brief", brief, profile=profile)
        members = ws("task", "list", "--job", args.job, profile=profile)["tasks"]
        if shown["job"] != args.job or args.task not in members or json.loads(shown["brief"]) != definition:
            raise RuntimeError("Job or Task read-back differs from the proposal")
        readback = dict(project=status["project"], folder=status["folder"], job=shown["job"],
                        task=shown["id"], **json.loads(shown["brief"]), profile=profile,
                        brief=str(brief), evidence_dir=str(session / "evidence"))
        save("readback.json", readback)
        print(json.dumps(readback, indent=2))


if __name__ == "__main__":
    main()
