"""What a mutation tool that could not run leaves in the report.

The file scores pessimistically and the run gets one ask per
tool, so a crashed tool never loses the other metrics.
"""

import re

from quality_metrics.deferred import DEFERRED_LABEL

# Each mutation record counts one surviving or unchecked mutant
# against a limit of zero, so every such record is over it. It
# lives here, not in mutation.py, because mutation.py imports
# this module.
MUTATION_LIMIT = 0


def cannot_run_record(path, ranges, status):
    """One flagged pessimistic record for a file whose mutation
    tool failed."""
    return {
        "file": path, "line": ranges[0][0], "metric": "mutation", "value": 1,
        "limit": MUTATION_LIMIT, "scope": "file", "mutator": None, "replacement": None,
        "status": status, "pessimistic": True, "label": DEFERRED_LABEL,
    }


ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
ERROR_LOG_LEVEL = re.compile(r"\bERROR\b")

# pytest marks the exception line of a failure or a collection
# error with a leading `E`, below an `ERROR collecting` banner
# that names only the test file.
PYTEST_EXCEPTION_LINE = re.compile(r"^E\s+(\S.*)$")
TRACEBACK_HEADER = "Traceback (most recent call last):"


def _quoted_line(message):
    """The line of `message` that names the error, with ANSI
    colour codes removed.

    - The first exception line pytest marks with `E`, when one
      exists.
    - Else a Python traceback's final exception line, ahead of
      any ERROR-level line: a pytest `ERROR at setup` banner
      carries the word but names only the test.
    - Else the first Stryker ERROR-level log line.
    - Else the first non-empty line.
    """
    lines = [ANSI_ESCAPE.sub("", line).rstrip() for line in message.splitlines()]
    lines = [line for line in lines if line.strip()]
    pytest_exceptions = [match.group(1) for match in map(PYTEST_EXCEPTION_LINE.match, lines) if match]
    if pytest_exceptions:
        return pytest_exceptions[0]
    if TRACEBACK_HEADER in lines:
        return _final_exception_line(lines)
    error_lines = [line.strip() for line in lines if ERROR_LOG_LEVEL.search(line)]
    if error_lines:
        return error_lines[0]
    return (lines or ["no output"])[0].strip()


def _final_exception_line(lines):
    """The first unindented line below the last traceback
    header, since frames are indented and the exception line is
    not. pytest's summary lines follow it, also unindented.
    A header with no such line is quoted itself."""
    last_header = len(lines) - 1 - lines[::-1].index(TRACEBACK_HEADER)
    below_header = lines[last_header + 1:]
    unindented = [line for line in below_header if not line[0].isspace()]
    return (unindented or [TRACEBACK_HEADER])[0]


def cannot_run_ask(tool, paths, error):
    """The one ask a tool's failed files raise, quoting the line
    of the last failure that names the error.

    The reason counts the files rather than naming them, since
    the verdict renders it as a one-line heading. The paths ride
    in `failed_paths`, which the verdict lists one per
    bullet."""
    noun = "file" if len(paths) == 1 else "files"
    quoted_line = _quoted_line(str(error))
    return {
        "tool": tool, "metric": "mutation",
        "reason": f"{tool} could not run on {len(paths)} {noun}: {quoted_line}",
        "failed_paths": list(paths),
        "choices": ["fix now", "defer"],
    }
