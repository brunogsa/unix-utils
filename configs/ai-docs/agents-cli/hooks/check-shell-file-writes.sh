#!/bin/bash
# Delete after 2027-01-04, once no session started before the
# cut-over is still running: such a session still names this .sh in its loaded
# settings.

# Claude Code blocks only on exit 2, so a guard crash (python
# exits 1) must still block the call.
python3 "$(dirname "$0")/check-shell-file-writes.py" || exit 2
