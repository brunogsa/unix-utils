"""retention.py - the one retention period for runtime files.

Usage:
  from retention import RETENTION_DAYS, prune_older_than

stdin: none
stdout: none
exit: not a command; see prune-runtime.py for the command line
"""

import os
import shutil
from datetime import datetime, timedelta, timezone

RETENTION_DAYS = 45


def newest_write_inside(directory):
    """Newest mtime of the directory and of everything under it,
    never following a symlink."""
    newest = os.lstat(directory).st_mtime
    for root, folders, files in os.walk(directory):
        for name in folders + files:
            newest = max(newest, os.lstat(os.path.join(root, name)).st_mtime)
    return newest


def prune_older_than(folder, now=None):
    """Delete each file or directory directly inside folder last
    written more than RETENTION_DAYS before now (default: the
    current time). A directory's last write is the newest write
    anywhere inside it, and it is deleted whole. Never follows a
    symlink.
    """
    now = now or datetime.now(timezone.utc)
    cutoff = (now - timedelta(days=RETENTION_DAYS)).timestamp()
    with os.scandir(folder) as entries:
        for entry in entries:
            if entry.is_dir(follow_symlinks=False):
                is_stale = newest_write_inside(entry.path) < cutoff
                delete = shutil.rmtree
            elif entry.is_file(follow_symlinks=False):
                is_stale = entry.stat(follow_symlinks=False).st_mtime < cutoff
                delete = os.remove
            else:
                continue
            if is_stale:
                delete(entry.path)
