"""retention.py - the one retention period for runtime files.

Usage:
  from retention import RETENTION_DAYS, prune_older_than

stdin: none
stdout: none
exit: not a command; see prune-runtime.py for the command line
"""

import os
from datetime import datetime, timedelta, timezone

RETENTION_DAYS = 45


def prune_older_than(folder, now=None):
    """Delete each file directly inside folder last written
    more than RETENTION_DAYS before now (default: the current
    time). Never follows a symlink.
    """
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=RETENTION_DAYS)).timestamp()
    with os.scandir(folder) as entries:
        for entry in entries:
            is_plain_file = entry.is_file(follow_symlinks=False)
            if is_plain_file and entry.stat(follow_symlinks=False).st_mtime < cutoff:
                os.remove(entry.path)
