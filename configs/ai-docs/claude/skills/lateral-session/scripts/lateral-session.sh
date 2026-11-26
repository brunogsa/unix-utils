#!/usr/bin/env bash
# Opens a new tmux window in <repo-dir> running claude or codex
# with the contents of <prompt-file> as its first message.
#
# Usage: lateral-session.sh [--tool claude|codex]
#          <repo-dir> <prompt-file>.
#
# --tool names the receiving tool; the default is claude.
#
# Exits 2 with a `lateral-session: refused` stderr prefix when
# $TMUX is unset, <repo-dir> does not exist or the tool is
# unknown; no window opens.
#
# Fire-and-forget: no stdout, and tmux's exit code and stderr
# pass through on failure.

tool="claude"

while [ "$#" -gt 0 ]; do
  case "$1" in
    --tool) tool="${2-}"; shift 2 ;;
    *) break ;;
  esac
done

repo_dir="${1-}"
prompt_file="${2-}"

if [ -z "${TMUX:-}" ]; then
  echo "lateral-session: refused - not inside tmux" >&2
  exit 2
fi

if [ ! -d "$repo_dir" ]; then
  echo "lateral-session: refused - no such dir: $repo_dir" >&2
  exit 2
fi

case "$tool" in
  claude|codex) ;;
  *)
    echo "lateral-session: refused - unknown tool: $tool" >&2
    exit 2
    ;;
esac

# `--` keeps a prompt starting with `-` from being parsed as a
# tool option. The prompt travels by file path in the window
# environment, so its bytes never pass through tmux quoting.
exec tmux new-window -c "$repo_dir" \
  -e "LATERAL_PROMPT_FILE=$prompt_file" \
  "$tool -- \"\$(cat \"\$LATERAL_PROMPT_FILE\")\""
