#!/usr/bin/env bash
# Opens a new tmux window in <repo-dir> running claude or codex
# with the contents of <prompt-file> as its first message.
#
# Usage: lateral-session.sh [--tool claude|codex]
#          [--handoff-dest <dir> --tasklist <file>
#           --notes <file> --scratchpad <dir>]
#          <repo-dir> <prompt-file>.
#
# --tool names the receiving tool; the default is claude.
#
# --handoff-dest copies the tasklist, the notes and the
# scratchpad into the receiving session's folder before the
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

tool="claude"
handoff_dest=""
tasklist=""
notes=""
scratchpad=""

while [ "$#" -gt 0 ]; do
  case "$1" in
    --tool|--handoff-dest|--tasklist|--notes|--scratchpad)
      # `shift 2` shifts nothing on one argument, so a value
      # flag with no value would match itself forever.
      if [ "$#" -lt 2 ]; then
        echo "lateral-session: refused - $1 needs a value" >&2
        exit 2
      fi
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

if [ -n "$handoff_dest" ]; then
  if [ ! -f "$tasklist" ]; then
    echo "lateral-session: refused - missing hand-off file: ${tasklist:-<--tasklist not passed>}" >&2
    exit 2
  fi
  if [ ! -f "$notes" ]; then
    echo "lateral-session: refused - missing hand-off file: ${notes:-<--notes not passed>}" >&2
    exit 2
  fi
  if [ ! -d "$scratchpad" ]; then
    echo "lateral-session: refused - missing hand-off scratchpad: ${scratchpad:-<--scratchpad not passed>}" >&2
    exit 2
  fi
  if ! {
    mkdir -p "$handoff_dest/scratchpad" &&
      cp "$tasklist" "$handoff_dest/tasklist.md" &&
      cp -R "$scratchpad/." "$handoff_dest/scratchpad/" &&
      cp "$notes" "$handoff_dest/scratchpad/notes.md"
  }; then
    echo "lateral-session: refused - hand-off copy failed into: $handoff_dest" >&2
    exit 2
  fi
fi

# `--` keeps a prompt starting with `-` from being parsed as a
# tool option. The prompt travels by file path in the window
# environment, so its bytes never pass through tmux quoting.
exec tmux new-window -c "$repo_dir" \
  -e "LATERAL_PROMPT_FILE=$prompt_file" \
  "$tool -- \"\$(cat \"\$LATERAL_PROMPT_FILE\")\""
