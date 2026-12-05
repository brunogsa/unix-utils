import sys
from pathlib import Path

import pytest

FORMATTER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FORMATTER))


def test_width_uses_utf16_and_exempts_fully_commented_bare_urls():
    from comment_format.languages import LANGUAGES
    from comment_format.rules import check_comments

    text = (
        '\ufeff"""\r\n'
        "https://example.com/docstring\r\n"
        '"""\r\n'
        'x = "\U0001f600" # \U0001f600\r\n'
        "# \U0001f600 1234567\r\n"
        "# https://example.com/comment\r\n"
        "# https://example.com/comment\u0085"
    )
    report = check_comments(text, "example.py", LANGUAGES["python"], 13, 4)
    assert [(violation.line, violation.chars) for violation in report.width] == [(4, 14)]
    assert report.full_comment_lines == {4, 5, 6}
    assert report.code_gaps == [5]
    assert report.sentence_breaks == []


def test_bare_url_space_follows_javascript_whitespace():
    from comment_format.languages import LANGUAGES
    from comment_format.rules import check_comments

    text = "# https://example.com/one\u0085end\n# https://example.com/two\u00a0end"
    report = check_comments(text, "example.sh", LANGUAGES["shell"], 24, 4)
    assert [(violation.line, violation.chars) for violation in report.width] == [(2, 29)]


def test_reports_bullets_and_code_gaps_in_source_order():
    from comment_format.languages import LANGUAGES
    from comment_format.rules import check_comments

    text = (
        "#!/bin/sh\n"
        "# Usage:\n"
        "#   printf '%s' example\n"
        "#\n"
        "printf '%s' hello\n"
        "#   - first\n"
        "#     continuation\n"
        "#     - nested\n"
        "#   - second\n"
        "#\n"
        "if test -f f; then\n"
        "    # scope opener.\n"
        "fi\n"
        "# after code.\n"
    )
    report = check_comments(text, "example.sh", LANGUAGES["shell"], 64, 3)
    assert report.code_gaps == [6, 14]
    assert report.bullet_spacing == [6, 9]
    assert report.bullet_blanks == [7]
    assert report.sentence_breaks == [9]
    assert [(item.start_line, item.end_line, item.length) for item in report.paragraphs] == [
        (6, 9, 4)
    ]


def test_scoped_paragraph_reporting_uses_overlap_and_repair_requires_all_lines():
    from comment_format.languages import LANGUAGES
    from comment_format.rules import check_comments, filter_changed_lines

    text = "value = 1\n# A line.\n# A particularly long second line.\n# Third line."
    report = check_comments(text, "example.py", LANGUAGES["python"], 20, 2)
    partial = filter_changed_lines(report, {3})
    partial_fix = filter_changed_lines(report, {3}, fix=True)
    complete_fix = filter_changed_lines(report, {2, 3, 4}, fix=True)
    assert [(item.start_line, item.end_line) for item in partial.paragraphs] == [(2, 4)]
    assert partial_fix.paragraphs == []
    assert complete_fix.paragraphs == report.paragraphs
    assert partial.width == report.width
    assert partial.code_gaps == []
    assert report.code_gaps == [2]


@pytest.mark.parametrize(
    ("source", "max_chars", "max_lines", "expected"),
    [
        pytest.param(
            "# \U0001f600 red blue\r\n# trailing words.\r\nunchanged = 3\r\n",
            12,
            4,
            "# \U0001f600 red\n# blue\n# trailing\n# words.\nunchanged = 3\r\n",
            id="greedy-utf16-reflow-keeps-untouched-crlf",
        ),
        pytest.param(
            "value = 1\n#   - a long bullet with words\n#   - next.\n",
            17,
            4,
            "value = 1\n\n# - a long bullet\n#   with words\n#\n# - next.\n",
            id="ordered-bullet-spacing-code-gap-and-bullet-blank",
        ),
        pytest.param(
            '"""An over-long docstring stays intact."""\n'
            'value = "# string literal"  # trailing comment stays\n'
            '\n# Usage:\n#   python --verbose --label "two words"\n'
            '#\n# https://example.com/keep-this-url',
            24,
            4,
            '"""An over-long\n'
            'docstring stays\n'
            'intact."""\n'
            'value = "# string literal"  # trailing comment stays\n'
            '\n# Usage:\n#   python --verbose --label "two words"\n'
            '#\n# https://example.com/keep-this-url',
            id="protect-docstrings-inline-code-literal-examples-and-url",
        ),
        pytest.param(
            "# First sentence.\n# A second sentence.\n# A third sentence.\n# Fourth.",
            32,
            2,
            "# First sentence.\n# A second sentence.\n#\n# A third sentence.\n# Fourth.",
            id="paragraph-splits-at-latest-sentence-within-cap",
        ),
        pytest.param(
            "# Use `an atomic expression` carefully now.\n",
            22,
            4,
            "# Use `an atomic expression`\n# carefully now.\n",
            id="backtick-span-remains-atomic",
        ),
    ],
)
def test_repair_preserves_expected_bytes_and_converges(source, max_chars, max_lines, expected):
    from comment_format.fixing import fix_comments
    from comment_format.languages import LANGUAGES
    from comment_format.rules import check_comments

    current = source.encode()
    writes = []

    def read_text():
        return current.decode()

    def check():
        return check_comments(read_text(), "example.py", LANGUAGES["python"], max_chars, max_lines)

    def write_text(updated):
        nonlocal current
        current = updated.encode()
        writes.append(current)

    assert fix_comments(read_text, write_text, check, max_chars, max_lines)
    assert current == expected.encode()
    writes.clear()
    assert fix_comments(read_text, write_text, check, max_chars, max_lines)
    assert writes == []


def test_repair_rechecks_scope_after_inserting_a_blank():
    from comment_format.fixing import fix_comments
    from comment_format.languages import LANGUAGES
    from comment_format.rules import check_comments, filter_changed_lines

    current = "value = 1\n# A long prose line\n# followed by more words."
    checks = []

    def write_text(updated):
        nonlocal current
        current = updated

    def check():
        checks.append(current)
        report = check_comments(current, "example.py", LANGUAGES["python"], 16, 4)
        changed = {3} if "\n\n" in current else {2}
        return filter_changed_lines(report, changed, fix=True)

    assert fix_comments(lambda: current, write_text, check, 16, 4)
    assert current == "value = 1\n\n# A long prose\n# line followed\n# by more words."
    assert checks[1].splitlines()[1] == "# A long prose line"
    assert checks[2].splitlines()[1] == ""
