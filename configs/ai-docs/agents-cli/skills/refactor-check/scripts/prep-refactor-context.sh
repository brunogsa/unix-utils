#!/bin/bash
# Shim for callers of the old name. Delete after 2027-01-04.
exec python3 "$(dirname "$0")/prep-refactor-context.py" "$@"
