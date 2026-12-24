import importlib.util
from pathlib import Path

import pytest

PY_LIB = Path(__file__).resolve().parent.parent / "parse-fences.py"

CORPUS = {
    "backtick fence opens and closes": (
        ["text", "```", "code", "```", "after"],
        ["text", "open", "body", "close", "text"],
    ),
    "tilde fence opens and closes": (
        ["text", "~~~", "code", "~~~", "after"],
        ["text", "open", "body", "close", "text"],
    ),
    "a longer run of the same character closes the fence": (
        ["```", "code", "`````"],
        ["open", "body", "close"],
    ),
    "a shorter run of the same character does not close the fence": (
        ["````", "code", "```", "still code", "````"],
        ["open", "body", "body", "body", "close"],
    ),
    "a different marker character does not close the fence": (
        ["```", "~~~", "code", "```"],
        ["open", "body", "body", "close"],
    ),
    "a tilde run does not close a backtick fence of the same length": (
        ["~~~", "```", "~~~"],
        ["open", "body", "close"],
    ),
    "a closing candidate with an info string does not close the fence": (
        ["```", "```python", "code", "```"],
        ["open", "body", "body", "close"],
    ),
    "trailing spaces after the closing run still close the fence": (
        ["```", "code", "```  ", "after"],
        ["open", "body", "close", "text"],
    ),
    "a bare inner fence inside a longer fence stays content": (
        ["````markdown", "```", "## Fake Heading", "````", "after"],
        ["open", "body", "body", "close", "text"],
    ),
    "an indented fence is not a fence": (
        ["  ```", "code", "  ```"],
        ["text", "text", "text"],
    ),
    "a second fence after a closed one opens again": (
        ["```", "a", "```", "gap", "~~~", "b", "~~~"],
        ["open", "body", "close", "text", "open", "body", "close"],
    ),
}

UNCLOSED_LINES = ["intro", "```", "code", "~~~", "more code"]
UNCLOSED_OPENER_LINE = 2
BALANCED_LINES = ["```", "code", "```"]


def load_python_lib():
    spec = importlib.util.spec_from_file_location("parse_fences", PY_LIB)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot build an import spec for {PY_LIB}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def python_tokens(lines):
    lib = load_python_lib()
    in_fence, fence_char, fence_len = False, "", 0
    tokens = []
    for text in lines:
        was_in_fence = in_fence
        in_fence, fence_char, fence_len = lib.toggle_fence(
            text, in_fence, fence_char, fence_len
        )
        if not was_in_fence and in_fence:
            tokens.append("open")
        elif was_in_fence and not in_fence:
            tokens.append("close")
        else:
            tokens.append("body" if in_fence else "text")
    return tokens


class TestPythonLibrary:
    def test_masks_only_code_between_equal_backtick_runs(self):
        lib = load_python_lib()
        text = "<details> `</details>` and ``a ` <details> b`` </details>"

        assert lib.mask_inline_code(text) == "<details> code and code </details>"

    def test_unmatched_backticks_leave_markup_visible(self):
        lib = load_python_lib()
        text = "``<details>`"

        assert lib.mask_inline_code(text) == text

    @pytest.mark.parametrize("name", list(CORPUS))
    def test_marks_each_line_the_way_the_commonmark_rule_requires(self, name):
        lines, expected = CORPUS[name]
        assert python_tokens(lines) == expected

    def test_reports_the_line_where_the_unclosed_fence_opened(self):
        lib = load_python_lib()
        assert lib.find_unclosed_fence(UNCLOSED_LINES) == UNCLOSED_OPENER_LINE

    def test_reports_no_unclosed_fence_when_every_fence_is_closed(self):
        lib = load_python_lib()
        assert lib.find_unclosed_fence(BALANCED_LINES) is None

    def test_accepts_a_vertical_tab_closer_by_default_only(self):
        lib = load_python_lib()
        lines = ["```", "code", "```\v"]

        assert lib.find_unclosed_fence(lines) is None
        assert lib.find_unclosed_fence(lines, closing_whitespace=" \t") == 1


OUTSIDE = ("", False, "")
BODY = ("", True, "")
OPEN = ("open", True, "")
CLOSE = ("close", False, "")

INDENTED_CASES = [
    (
        ["- item", "  ~~~md", "  **Note:** x", "  ~~~", "after"],
        [OUTSIDE, ("open", True, "md"), BODY, CLOSE, OUTSIDE],
        [OUTSIDE] * 5,
    ),
    (
        ["\t~~~mermaid", "graph TD", "\t~~~", "after"],
        [("open", True, "mermaid"), BODY, CLOSE, OUTSIDE],
        [OUTSIDE] * 4,
    ),
    (
        ["~~~", "code", "    ~~~  \t", "after"],
        [OPEN, BODY, ("close", False, "  \t"), OUTSIDE],
        [OPEN, BODY, BODY, BODY],
    ),
    (
        ["  ~~~", "  ~~~python", "  ~~~"],
        [OPEN, ("inner", True, "python"), CLOSE],
        [OUTSIDE] * 3,
    ),
    (
        ["  ~~~~", "  ~~~", "  ~~~~"],
        [OPEN, ("inner", True, ""), CLOSE],
        [OUTSIDE] * 3,
    ),
    (["\f~~~", "text"], [OUTSIDE] * 2, [OUTSIDE] * 2),
    (["~~~", "body", "~~~"], [OPEN, BODY, CLOSE], [OPEN, BODY, CLOSE]),
]


class TestIndentAwareEventScan:
    @pytest.mark.parametrize("lines, expected, column_zero", INDENTED_CASES)
    def test_reports_fence_events_with_and_without_indent_tolerance(
        self, lines, expected, column_zero
    ):
        lib = load_python_lib()
        assert lib.scan_fence_events(lines, indent=True)[0] == expected
        assert lib.scan_fence_events(lines)[0] == column_zero

    def test_reports_the_line_of_an_indented_fence_left_open(self):
        lib = load_python_lib()
        _, opener_line = lib.scan_fence_events(["intro", "  ~~~md", "body"], indent=True)
        assert opener_line == 2

    def test_reports_no_open_fence_when_every_indented_fence_closes(self):
        lib = load_python_lib()
        _, opener_line = lib.scan_fence_events(["  ```", "x", "  ```"], indent=True)
        assert opener_line is None
