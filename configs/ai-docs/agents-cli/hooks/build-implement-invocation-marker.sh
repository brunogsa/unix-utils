#!/bin/bash
# Delete after 2027-01-04, once no session started before the
# cut-over is still running: such a session still names this
# .sh in its loaded settings.

# A UserPromptSubmit hook that exits 2 erases the typed prompt,
# so a marker crash must still let the prompt through.
python3 "$(dirname "$0")/build-implement-invocation-marker.py" "$@" || exit 0
