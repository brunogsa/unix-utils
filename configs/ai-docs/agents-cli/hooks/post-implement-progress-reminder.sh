#!/bin/bash
# Delete after 2027-01-04, along with the
# claude-implement-compact-reminder.sh alias, once no session
# started before the cut-over is still running: such a
# session still names this .sh in its loaded settings.
exec python3 "$(dirname "$0")/post-implement-progress-reminder.py"
