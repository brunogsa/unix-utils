#!/bin/bash
# Delete after 2027-01-04, along with the
# claude-implement-stop-hook.sh alias, once no session
# started before the cut-over is still running: such a
# session still names this .sh in its loaded settings.

# Claude Code treats exit 1 as a non-blocking error, so a gate
# crash (python exits 1) maps to exit 2 to keep Claude running.
# --check answers through exit 1 on purpose, so it forwards
# the exit code unchanged.
if [ "${1:-}" = "--check" ]; then
  exec python3 "$(dirname "$0")/check-unfinished-implement-units.py" "$@"
fi
python3 "$(dirname "$0")/check-unfinished-implement-units.py" "$@" || exit 2
