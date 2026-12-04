#!/bin/bash
# Delete after 2027-01-04, along with the
# claude-stop-orchestrator.sh alias, once no session
# started before the cut-over is still running: such a
# session still names this .sh in its loaded settings.

# Never map a crash to exit 2: it sends Claude back to work.
python3 "$(dirname "$0")/run-session-stop-checks.py" "$@"
