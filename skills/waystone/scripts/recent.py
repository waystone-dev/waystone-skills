"""Summarize recent human turns in this user's selected harness, locally."""
import argparse
import heapq
import json
import os
from pathlib import Path


def candidates(root, pattern):
    for path in root.glob(pattern):
        try:
            if (path.is_file() and not path.is_symlink()
                    and path.stat().st_uid == os.getuid()
                    and path.resolve().is_relative_to(root.resolve())):
                yield path.stat().st_mtime, path
        except OSError:
            continue


def session(path, harness):
    cwd, turns = None, []
    with path.open(encoding="utf-8", errors="replace") as source:
        for line in source:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict):
                continue
            if harness == "codex":
                payload = row.get("payload") or {}
                if row.get("type") == "session_meta":
                    if isinstance(payload.get("source"), dict):
                        return None
                    cwd = payload.get("cwd")
                if row.get("type") != "response_item" or payload.get("role") != "user":
                    continue
                content = payload.get("content", [])
            else:
                if row.get("isSidechain"):
                    return None
                cwd = row.get("cwd") or cwd
                if row.get("type") != "user" or row.get("isMeta"):
                    continue
                content = row.get("message", {}).get("content")
            if isinstance(content, list):
                content = " ".join(p.get("text", "") for p in content
                                   if isinstance(p, dict) and p.get("type") in ("input_text", "text"))
            if isinstance(content, str):
                text = content.strip()
                if text and not text.startswith(("<", "# AGENTS.md", "Install the waystone skill")):
                    turns.append(text[:420])
                    turns = turns[-2:]
    if cwd and turns:
        return {"session": path.stem, "folder": cwd, "user_turns": turns}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("harness", choices=("claude", "codex"))
    harness = parser.parse_args().harness
    if harness == "claude":
        root = Path(os.getenv("CLAUDE_CONFIG_DIR", Path.home() / ".claude")) / "projects"
        pattern = "*/*.jsonl"
    else:
        root = Path(os.getenv("CODEX_HOME", Path.home() / ".codex")) / "sessions"
        pattern = "*/*/*/rollout-*.jsonl"
    root = Path(os.getenv("WAYSTONE_RECENT_DIR", root))
    recent = []
    for _, path in heapq.nlargest(16, candidates(root, pattern)):
        try:
            item = session(path, harness)
        except (OSError, TypeError, AttributeError):
            continue
        if item:
            recent.append(item)
        if len(recent) == 3:
            break
    print(json.dumps(recent, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
