"""Read-only format checks for Markdown review bodies."""

from difflib import SequenceMatcher
from pathlib import Path
import runpy


CHECKERS = Path(__file__).resolve().parent
HARD_WRAP = runpy.run_path(str(CHECKERS / "check-hard-wrap.py"))


def changed_line_numbers(original, revised):
    matcher = SequenceMatcher(None, original, revised, autojunk=False)
    changed_lines = set()
    deleted_gaps = set()
    for operation, _, _, start, end in matcher.get_opcodes():
        if operation == "delete":
            deleted_gaps.add(start)
        elif operation != "equal":
            changed_lines.update(range(start + 1, end + 1))
    return changed_lines, deleted_gaps


def json_problems(body, original):
    if "```" not in body and "~~~" not in body:
        return []

    formatter = runpy.run_path(str(CHECKERS / "format-human-json.py"))
    changed_lines, deleted_gaps = None, ()
    if original is not None:
        markdown_lines = formatter["markdown_lines"]
        changed_lines, deleted_gaps = changed_line_numbers(markdown_lines(original), markdown_lines(body))
    try:
        formatted = formatter["format_markdown"](body, changed_lines=changed_lines, deleted_gaps=deleted_gaps)
    except (ValueError, RecursionError) as error:
        return [str(error)]
    if formatted == body:
        return []
    return ["JSON code blocks need human-facing JSON formatting"]


def format_problems(body, *, original=None):
    """Return formatting diagnostics, scoped to changes when an
    original is supplied."""
    lines = body.splitlines()
    if original is None:
        wraps = HARD_WRAP["find_hits"](lines)
    else:
        wraps = HARD_WRAP["find_new_hits"](original.splitlines(), lines)
    problems = [f"hard-wrap on body line {line} ({reason})" for line, reason in wraps]
    return problems + json_problems(body, original)
