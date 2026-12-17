#!/usr/bin/env python3
"""check-agent-contracts-before-stop.py - at review handoff,
gate on agent-file contract violations THIS session wrote.

The hook uses `scripts/check-agent-contract.py` relative to
the shared agents-cli directory. It validates frontmatter
and the six-heading body contract or the "## Shadows"
carve-out.

agent-standards asks the model to run the checker after
editing an agent file. The Stop hook enforces it once at
handoff because PostToolUse would check the whole directory
on every Edit or Write in every session.

The session filter reads transcript_path for this session's
Edit, Write and NotebookEdit calls, keeping only .md files
directly inside an agents/ directory.

The repo filter keeps agent files whose physical paths sit
inside the git repo holding the hook. Project-local agents
in another repo follow that repo's conventions.

The output filter drops rows for untouched files so a
pre-existing violation in the checked directory cannot
block unrelated sessions.

The stop_hook_active guard prevents a stop-block loop. It
also skips the post-fix stop, so the block tells the session
to re-run the checker.

Silently exit 0 if the checker is missing or nonexecutable,
the event is malformed, or transcript_path is missing or
unreadable.

Also exit 0 if no agent files in the hook's repo were
touched, or the checker reports no violations in them.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

WRITE_TOOLS = frozenset({"Edit", "Write", "NotebookEdit"})
AGENT_FILE = re.compile(r"/agents/[^/]+\.md$")
CHECKER_NAME = "check-agent-contract.py"


def read_event(raw):
    try:
        event = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return event if isinstance(event, dict) else {}


def get_tool_uses(row):
    message = row.get("message") if isinstance(row, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    return [item for item in content if isinstance(item, dict)] if isinstance(content, list) else []


def get_written_path(tool_use):
    tool_input = tool_use.get("input")
    path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    is_write = tool_use.get("type") == "tool_use" and tool_use.get("name") in WRITE_TOOLS
    return path if is_write and isinstance(path, str) and path else None


def parse_row(line):
    try:
        return json.loads(line)
    except json.JSONDecodeError:
        return None


def get_session_files(transcript):
    """Malformed transcript lines are skipped, so one bad row
    cannot hide the rest."""
    paths = set()
    with open(transcript, encoding="utf-8", errors="replace") as lines:
        for line in lines:
            written = (get_written_path(tool_use) for tool_use in get_tool_uses(parse_row(line)))
            paths.update(path for path in written if path)
    return sorted(paths)


def get_repo_root():
    hook_dir = Path(__file__).resolve().parent
    completed = subprocess.run(
        ["git", "-C", str(hook_dir), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
    )
    toplevel = completed.stdout.strip()
    return os.path.realpath(toplevel) if completed.returncode == 0 and toplevel else None


def is_inside(path, repo_root):
    """Compared by physical path, so an edit made through the
    ~/.claude/agents symlink still counts."""
    directory = os.path.dirname(path)
    if not os.path.isdir(directory):
        return False
    return (os.path.realpath(directory) + "/").startswith(repo_root + "/")


def get_directory_violations(checker, directory):
    """Pair a checker's '== <base>.md' path with the reason
    from each following '  - <reason>' row."""
    completed = subprocess.run([checker, directory], capture_output=True, text=True, check=False)
    violations = []
    current = None
    for line in completed.stdout.splitlines():
        if line.startswith("== "):
            current = f"{directory}/{line[3:]}"
        elif line.startswith("  - ") and current:
            violations.append((current, line[4:]))
    return violations


def get_block_reason(violations):
    grouped = {}
    for path, reason in violations:
        grouped.setdefault(path, []).append(reason)
    listed = "; ".join(f"{path} ({', '.join(reasons)})" for path, reasons in grouped.items())
    return (
        f"Agent files you edited this session are off the agent-standards contract - {listed}. "
        f"Fix them, then confirm with: {CHECKER_NAME} <agents-directory> (exit 0 = clean)."
    )


def get_touched_agent_files(event):
    transcript = event.get("transcript_path")
    if not isinstance(transcript, str) or not os.path.isfile(transcript):
        return []
    return [path for path in get_session_files(transcript) if AGENT_FILE.search(path)]


def get_touched_violations(checker, agent_files):
    directories = sorted({os.path.dirname(path) for path in agent_files})
    touched = set(agent_files)
    violations = []
    for directory in directories:
        if os.path.isdir(directory):
            violations += get_directory_violations(checker, directory)
    return [violation for violation in violations if violation[0] in touched]


def main():
    event = read_event(sys.stdin.read())
    if event.get("stop_hook_active") is True:
        return 0
    checker = str(Path(__file__).resolve().parent.parent / "scripts" / CHECKER_NAME)
    if not os.access(checker, os.X_OK):
        return 0
    agent_files = get_touched_agent_files(event)
    repo_root = get_repo_root() if agent_files else None
    in_repo_files = [path for path in agent_files if repo_root and is_inside(path, repo_root)]
    violations = get_touched_violations(checker, in_repo_files) if in_repo_files else []
    if violations:
        print(json.dumps({"decision": "block", "reason": get_block_reason(violations)}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
