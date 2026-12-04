#!/bin/bash
# Delete after 2027-01-04, along with the
# claude-rename-guard-stop-hook.sh alias, once no session
# started before the cut-over is still running: such a
# session still names this .sh in its loaded settings.

# Claude Code treats exit 1 as a non-blocking error, so a gate
# crash (python exits 1) maps to exit 2 to keep Claude running.
python3 "$(dirname "$0")/check-script-references-before-stop.py" "$@" || exit 2
