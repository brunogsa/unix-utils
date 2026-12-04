#!/bin/bash
# Delete after 2027-01-04, along with the
# claude-compact-skill-reload.sh alias, once no session
# started before the cut-over is still running: such a
# session still names this .sh in its loaded settings.
exec python3 "$(dirname "$0")/post-skill-reload-reminder.py"
