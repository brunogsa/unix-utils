"""Measures function length and file length in non-blank,
non-comment lines.

Code files count lines the way lizard counts NLOC; Bash counts
logical lines, as shellmetrics reads them. HTML and CSS have no
function syntax, so only their file length is measured, with a
plain count that drops blank lines and comment text.
"""

import re
from pathlib import Path

from quality_metrics.declaration import is_test_file
from quality_metrics.describe_callbacks import describe_callback_start_lines
from quality_metrics.functions import (
    BASH,
    measurement,
    run_function_tool,
    touched_functions,
)
from quality_metrics.repo_paths import repo_relative
from quality_metrics.tools import SHELLMETRICS_TOP_LEVEL, ToolError, bash_file_lloc

FUNCTION_LINES_LIMIT = 64
FILE_LINES_LIMIT = 512

# A test file is a flat list of independent cases bounded by its
# subject; per-test size, duplication and entangled-test metrics
# already cover what hurts in tests.
TEST_FILE_LINES_LIMIT = 2048

# A test file's function, such as a jest `it` callback or a
# fixture builder, sets up more data than a code function.
#
# A jest or vitest `describe` callback is not measured at all.
# It spans every case it groups, a whole spec for a root
# describe, while the test file limit and each case's own limit
# already bound it.
TEST_FUNCTION_LINES_LIMIT = 256

# HTML and CSS have no function syntax: only file length
# applies.
LANGUAGES_WITHOUT_FUNCTIONS = ("html", "css")

COMMENT_PATTERNS = {
    "html": re.compile(r"<!--.*?-->", re.DOTALL),
    "css": re.compile(r"/\*.*?\*/", re.DOTALL),
}

SCSS_SUFFIX = ".scss"

# SCSS adds `//` line comments. Strings and `url(...)` match
# first and are kept, so a `//` inside them stays code.
SCSS_COMMENT_PATTERN = re.compile(
    r"""("[^"\n]*"|'[^'\n]*'|url\([^)\n]*\))|/\*.*?\*/|//[^\n]*""",
    re.DOTALL,
)

# A lizard `--xml` File item holds Nr., NCSS, CCN, Functions;
# NCSS is the file's non-blank, non-comment line count.
LIZARD_FILE_NCSS = re.compile(
    r'<measure type="File">.*?<item name="[^"]*">\s*'
    r"<value>[^<]*</value>\s*<value>(\d+)</value>",
    re.DOTALL,
)


def measure(target, metrics):
    results = []
    if target.language not in LANGUAGES_WITHOUT_FUNCTIONS:
        results += _function_length_measurements(target)
    results.append(_file_length_measurement(target))
    return results


def function_lines_limit_for(target):
    """The function length limit `target` is held to: a test
    file's, or a code file's."""
    if _is_test_target(target):
        return TEST_FUNCTION_LINES_LIMIT
    return FUNCTION_LINES_LIMIT


def _function_length_measurements(target):
    limit = function_lines_limit_for(target)

    # A Bash script's top-level code is no function, so the file
    # length limit alone bounds it.
    functions = [
        function for function in touched_functions(target)
        if function.name != SHELLMETRICS_TOP_LEVEL
    ]
    if _is_test_target(target):
        describe_lines = describe_callback_start_lines(target.path.read_text())
        functions = [
            function for function in functions if function.start not in describe_lines
        ]
    return [
        measurement(target, "size", function.nloc, limit, function)
        for function in functions
    ]


def _file_length_measurement(target):
    if target.language in COMMENT_PATTERNS:
        lines = _count_web_lines(target)
    else:
        lines = _count_code_lines(target)
    limit = TEST_FILE_LINES_LIMIT if _is_test_target(target) else FILE_LINES_LIMIT
    return measurement(target, "size", lines, limit)


def _is_test_target(target):
    return is_test_file(repo_relative(Path.cwd(), target.repo_path or target.path))


def _count_web_lines(target):
    text = target.path.read_text()
    if target.path.suffix == SCSS_SUFFIX:
        without_comments = SCSS_COMMENT_PATTERN.sub(
            lambda match: match.group(1) or "", text
        )
    else:
        without_comments = COMMENT_PATTERNS[target.language].sub("", text)
    return sum(1 for line in without_comments.splitlines() if line.strip())


def _count_code_lines(target):
    if target.language == BASH:
        return bash_file_lloc(
            target.path,
            run=lambda command: run_function_tool(target.tool_policy, command),
        )
    output = run_function_tool(
        target.tool_policy, ["lizard", "--xml", str(target.path)]
    )
    match = LIZARD_FILE_NCSS.search(output)
    if match is None:
        raise ToolError(f"lizard reported no file length for {target.path}")
    return int(match.group(1))
