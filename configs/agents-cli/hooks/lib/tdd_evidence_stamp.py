"""The evidence-stamp line capture-tdd-evidence.py prints
after it appends an entry to a tdd-green-coder evidence file.

The line carries the sha256 of the entry it wrote, so whoever
reads the run's output can tell that entry from one typed by
hand. The script and the commit-evidence hook both compute the
digest here, so the two can never disagree on it.
"""

import hashlib
import re

# The entry line holding the sha256 of the full raw log a run
# saved, so a log edited after the run no longer matches it.
LOG_DIGEST_LINE = re.compile(r"^log-sha256: ([0-9a-f]{64})$")


def format_log_digest_line(log: bytes) -> str:
    return f"log-sha256: {hashlib.sha256(log).hexdigest()}"


def get_entry_digest(entry: str) -> str:
    # Surrounding whitespace is dropped, since a reader slicing
    # the file from one header to the next keeps the newlines
    # around the entry.
    return hashlib.sha256(entry.strip().encode("utf-8")).hexdigest()


def format_stamp_line(kind: str, digest: str) -> str:
    return f"evidence-stamp: {kind} {digest}"
