#!/usr/bin/env python3
"""check-agent-contracts-before-stop.py - at review handoff, gate on agent-file contract violations THIS session wrote.

Usage (Claude Code Stop hook, run by run-session-stop-checks.sh):
  stdin:  hook event JSON ({ session_id, stop_hook_active, transcript_path, ... })
  stdout: optional JSON ({ "decision": "block", "reason": "..." }) to keep Claude going

One checker, one gate: ~/.claude/scripts/check-agent-contract.py validates frontmatter
plus the six-heading body contract, or the "## Shadows" carve-out.

Rationale:
  agent-standards tells the model to run that checker after editing an agent file, but
  nothing enforced it. Stop is the cheaper event: PostToolUse would re-validate the whole
  directory on every Edit/Write in every session to catch a rare defect.

Scope - "agent files THIS SESSION wrote", narrowed three times:
- Session filter: files this session's own Edit/Write/NotebookEdit calls touched (read
  from transcript_path), keeping only a .md directly inside an agents/ directory.
- Repo filter: only agent files whose physical path sits inside the git repo holding
  this hook. Another repo's project-local .claude/agents follows its own convention.
- Output filter: the checker validates a whole directory, so its rows for files this
  session never touched are dropped; otherwise one pre-existing broken file would block
  every stop in every session.

Enforcement vs. loop-safety:
  stop_hook_active=true bows out, so this can never spin a stop-block loop. Because that
  guard skips the post-fix stop, the block tells the session to re-run the checker itself.

Safeguards (all silent exit 0 - never break Claude on a tooling or context gap):
- the checker is missing or not executable;
- the event is malformed, or transcript_path is missing or unreadable;
- no touched agent file, or none inside the hook's git repo;
- the checker is clean, or reports only files this session never touched.

NO env-var opt-out by design - a kill switch would let Claude silence its own contract
gate via a Bash call. To disable, remove this leg from run-session-stop-checks.sh.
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
    """Malformed transcript lines are skipped, so one bad row cannot hide the rest."""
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
    """Compared by physical path, so an edit made through the ~/.claude/agents symlink still counts."""
    directory = os.path.dirname(path)
    if not os.path.isdir(directory):
        return False
    return (os.path.realpath(directory) + "/").startswith(repo_root + "/")


def get_directory_violations(checker, directory):
    """Re-emit the checker's '== <base>.md' and '  - <reason>' rows as (path, reason) pairs."""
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
    checker = os.path.join(os.path.expanduser("~"), ".claude", "scripts", CHECKER_NAME)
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
