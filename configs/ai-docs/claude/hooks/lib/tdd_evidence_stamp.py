"""The evidence-stamp line capture-tdd-evidence.py prints
after it appends an entry to a tdd-coder evidence file.

The line carries the sha256 of the entry it wrote, so whoever
reads the run's output can tell that entry from one typed by
hand. The script and the commit-evidence hook both compute the
digest here, so the two can never disagree on it.
"""

import hashlib


def get_entry_digest(entry: str) -> str:
    # Surrounding whitespace is dropped, since a reader slicing
    # the file from one header to the next keeps the newlines
    # around the entry.
    return hashlib.sha256(entry.strip().encode("utf-8")).hexdigest()


def format_stamp_line(kind: str, digest: str) -> str:
    return f"evidence-stamp: {kind} {digest}"
