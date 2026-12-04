#!/bin/bash
# check-prose-after-edit - check Markdown after
# a Write or Edit.
#
# Usage (Claude Code hooks):
#   PostToolUse matcher Write|Edit -> read the stdin
#   payload, check the file(s) just written, report or stay
#   silent.
#
# PostToolUse surfaces findings to the author through stderr
# with exit 2.
#
# Scope: only lines this session itself added
# (--changed-only on every checker), never pre-existing
# content - "I just dont wanna us fixing what is already
# there."
#
# A file outside any git work tree has no baseline to diff
# against, so every line counts as new: it is checked whole,
# without --changed-only.
#
# Fail-open is the safety property this hook lives or dies
# by: a missing file, a missing checker, a checker that
# errors (e.g. a non-UTF-8 file), or a missing python3
# must all read as "no signal" and exit 0, never as a block.
#
# Any checker exit code other than 0 (clean) or 1
# (violations) is treated exactly that way, one checker at a
# time, so one broken checker never silences the others.
#
# Examples:
#   jq -n '{tool_name:"Write",
#     tool_input:{file_path:"/tmp/x.md"}}' \
#     | bash check-prose-after-edit.sh
#
#   jq -n '{tool_name:"Read",
#     tool_input:{file_path:"a.md"}}' \
#     | bash check-prose-after-edit.sh
#     # not a write -> silent

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHECK_PROSE="$script_dir/../scripts/check-prose-file.py"
[ -x "$CHECK_PROSE" ] || exit 0
INPUT=$(cat)
TOOL_NAME=$(printf '%s' "$INPUT" | jq -r '.tool_name // empty' 2>/dev/null)

case "$TOOL_NAME" in
  Write|Edit) ;;
  *) exit 0 ;;
esac

FILE_PATH=$(printf '%s' "$INPUT" | jq -r '.tool_input.file_path // empty' 2>/dev/null)
[ -n "$FILE_PATH" ] || exit 0

# LOCATE_EDITED_LINES_PY prints the line numbers an Edit's
# new_string occupies in the post-edit file, every occurrence,
# space-separated; nothing when new_string is empty or absent.
#
# Every occurrence, even without replace_all: the payload
# never says which copy the Edit wrote. The match is a
# substring one, so a short new_string also marks any other
# line containing it, re-reporting that line's old violations.
LOCATE_EDITED_LINES_PY='
import json, sys
new = json.load(sys.stdin).get("tool_input", {}).get("new_string")
if not isinstance(new, str) or not new:
    sys.exit(0)
with open(sys.argv[1], encoding="utf-8", errors="surrogateescape", newline="") as f:
    text = f.read()
written = new[:-1] if new.endswith("\n") else new
line_count = written.count("\n") + 1
lines = set()
start = text.find(new)
while start != -1:
    first = text.count("\n", 0, start) + 1
    lines.update(range(first, first + line_count))
    start = text.find(new, start + len(new))
print(" ".join(str(n) for n in sorted(lines)))
'

# why: an untracked or staged-new file has no git baseline, so
# without the Edit's own lines every pre-existing violation in
# it gets reported. get-changed-lines.py applies the set to
# such files only, so a file in HEAD keeps its git-diff scope.
#
# A new_string not found, a python3 failure, or a Write leaves
# the set unset, which checks the whole untracked file.
edited_lines=""
if [ "$TOOL_NAME" = "Edit" ] && [ -f "$FILE_PATH" ]; then
  edited_lines=$(printf '%s' "$INPUT" | python3 -c "$LOCATE_EDITED_LINES_PY" "$FILE_PATH" 2>/dev/null) || edited_lines=""
fi

exec "$CHECK_PROSE" --worktree "$FILE_PATH" "$edited_lines"
