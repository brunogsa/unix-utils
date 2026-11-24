"""The one write path every learning-store writer uses.

replace_locked swaps the pointers file, then the counts file,
as one run's whole output. A lock keeps two runs from
interleaving, and each file goes to a temp file beside it,
is fsynced, then renamed, so a crash leaves the previous
whole file in place.
"""

import fcntl
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

LOCK_FILE_NAME = ".store.lock"


@contextmanager
def locked(folder):
    """Hold an exclusive flock on the folder's lock file."""
    with open(Path(folder) / LOCK_FILE_NAME, "a") as lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        yield


def replace_whole_file(path, text):
    """Write text to a temp file beside path, fsync it, then
    rename it over path."""
    path = Path(path)
    descriptor, temp_name = tempfile.mkstemp(
        dir=path.parent, prefix=f"{path.name}.tmp-"
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as temp_file:
            temp_file.write(text)
            temp_file.flush()
            os.fsync(temp_file.fileno())
        os.replace(temp_name, path)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


def replace_locked(*, pointers_path, pointers_text, counts_path, counts_text):
    """Replace the pointers file, then the counts file, under
    the store lock."""
    with locked(Path(pointers_path).parent):
        replace_whole_file(pointers_path, pointers_text)
        replace_whole_file(counts_path, counts_text)
