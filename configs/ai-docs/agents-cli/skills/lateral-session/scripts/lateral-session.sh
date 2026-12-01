#!/usr/bin/env bash
# Opens a new tmux window in <repo-dir> running claude or codex
# with the contents of <prompt-file> as its first message.
#
# Usage: lateral-session.sh [--tool claude|codex]
#          [--handoff-dest <dir> --tasklist <file>
#           --notes <file> --scratchpad <dir>]
#          <repo-dir> <prompt-file>.
#
# Without --tool, the launcher detects the current CLI.
#
# --handoff-dest copies the tasklist, the notes and the
# scratchpad into a hand-off folder before the
# window opens: <dir>/tasklist.md, <dir>/scratchpad/notes.md
# and <dir>/scratchpad/*. All three sources are required.
#
# Exits 2 with a `lateral-session: refused` stderr prefix when
# $TMUX is unset, <repo-dir> does not exist, the tool is
# unknown, a hand-off source is missing or a value flag has no
# value; no window opens and nothing is copied.
#
# Fire-and-forget: no stdout, and tmux's exit code and stderr
# pass through on failure.

unset tool
handoff_dest=""
tasklist=""
notes=""
scratchpad=""

# refuse <reason> - the one exit path for a refused call: the
# stderr prefix and exit 2 are what callers and the test match.
refuse() {
  echo "lateral-session: refused - $1" >&2
  exit 2
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --tool|--handoff-dest|--tasklist|--notes|--scratchpad)
      # `shift 2` shifts nothing on one argument, so a value
      # flag with no value would match itself forever.
      [ "$#" -ge 2 ] || refuse "$1 needs a value"
      ;;
  esac
  case "$1" in
    --tool) tool="$2"; shift 2 ;;
    --handoff-dest) handoff_dest="$2"; shift 2 ;;
    --tasklist) tasklist="$2"; shift 2 ;;
    --notes) notes="$2"; shift 2 ;;
    --scratchpad) scratchpad="$2"; shift 2 ;;
    *) break ;;
  esac
done

repo_dir="${1-}"
prompt_file="${2-}"

[ -n "${TMUX:-}" ] || refuse "not inside tmux"

[ -d "$repo_dir" ] || refuse "no such dir: $repo_dir"

if [ -z "${tool+x}" ]; then
  tool=$({
    CDPATH= cd -P -- "$(dirname "${BASH_SOURCE[0]}")/../../.." &&
      ./scripts/get-agent-vendor.py
  } 2>&1) || refuse "could not detect current tool; pass --tool claude or --tool codex ($tool)"
fi

case "$tool" in
  claude|codex) ;;
  *) refuse "unknown tool: $tool" ;;
esac

if [ -n "$handoff_dest" ]; then
  [ -f "$tasklist" ] ||
    refuse "missing hand-off file: ${tasklist:-<--tasklist not passed>}"
  [ -f "$notes" ] ||
    refuse "missing hand-off file: ${notes:-<--notes not passed>}"
  [ -d "$scratchpad" ] ||
    refuse "missing hand-off scratchpad: ${scratchpad:-<--scratchpad not passed>}"
  {
    mkdir -p "$handoff_dest/scratchpad" &&
      cp "$tasklist" "$handoff_dest/tasklist.md" &&
      cp -R "$scratchpad/." "$handoff_dest/scratchpad/" &&
      cp "$notes" "$handoff_dest/scratchpad/notes.md"
  } || refuse "hand-off copy failed into: $handoff_dest"
fi

# `--` keeps a prompt starting with `-` from being parsed as a
# tool option. The prompt travels by file path in the window
# environment, so its bytes never pass through tmux quoting.

# Hooks inherit the daemon's env, so a daemon-backed session
# tints or titles the wrong pane.
tool_command="$tool"
[ "$tool" = codex ] && tool_command="codex --no-daemon"
exec tmux new-window -c "$repo_dir" \
  -e "LATERAL_PROMPT_FILE=$prompt_file" \
  "$tool_command -- \"\$(cat \"\$LATERAL_PROMPT_FILE\")\""
