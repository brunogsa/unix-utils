"""The e2e and integration specs a jest coverage run adds for
a changed source, and what one that fails leaves behind.

A workspace `test` script often keeps these specs out of a
plain run, so a source only they exercise would read as
uncovered without them.
"""

import importlib.util
import json
import os
import re
from pathlib import Path

from quality_metrics.cannot_run import ANSI_ESCAPE
from quality_metrics.repo_paths import repo_relative

EXCLUDED_SPECS_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "get-excluded-specs-for-range.py"

# jest opens each failure message with a `●` heading naming
# the suite or test, never the error itself.
JEST_FAILURE_HEADING = "●"

NO_FAILURE_MESSAGE = "jest gave no failure message"

# The heading jest prints over a suite that never loaded, with
# the load error on the next non-blank line.
JEST_SUITE_LOAD_HEADING = "● Test suite failed to run"

# The heading jest prints over a test's captured console output,
# which names no failing test, so it never counts as one.
JEST_CONSOLE_HEADING = "● Console"

# Long enough for a module path and the spec importing it,
# short enough to stay one readable line in the report.
ERROR_LINE_MAX_CHARS = 300

# Room for a failing test's full name, its matcher line and a
# few differing lines of its diff.
#
# Both stay under the doc-standards density cap of 512 chars
# and 64 words per paragraph, which the tooling ask's reason
# must pass after its "Each spec below failed" lead-in.
FAILED_TEST_REASON_MAX_CHARS = 448
FAILED_TEST_REASON_MAX_WORDS = 48

WORD = re.compile(r"\S+")

NO_TEST_NAME = "a test jest gave no name"

# The lines of a jest failure message that carry a value: the
# `- Expected` / `+ Received` diff header and differing lines,
# or the `Expected:` / `Received:` pair a scalar matcher prints.
JEST_VALUE_LINE_PREFIXES = ("-", "+", "Expected", "Received")

JEST_STACK_FRAME_PREFIX = "at "

# Joins a failure message's lines, since the reason renders
# inside one markdown bullet, where a newline would break it.
FAILURE_LINE_SEPARATOR = " | "


def _load_excluded_specs_script():
    spec = importlib.util.spec_from_file_location("get_excluded_specs_for_range", EXCLUDED_SPECS_SCRIPT_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {EXCLUDED_SPECS_SCRIPT_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_excluded_specs_script = _load_excluded_specs_script()


def is_integration_or_e2e_spec(path):
    test_directories = {"e2e", "integration", "__e2e__", "__integration__"}
    return bool(_excluded_specs_script.EXCLUDED_SPEC_PATTERN.search(str(path))) or any(
        part in test_directories for part in Path(path).parent.parts
    )


def e2e_specs_importing(repo, run_dir, changed_paths):
    """The absolute paths of the e2e and integration specs
    inside `run_dir` that import one of the repo-relative
    `changed_paths`, as get-excluded-specs-for-range.py
    matches them."""
    specs = _excluded_specs_script.get_excluded_specs_reaching(Path(repo), list(changed_paths))
    run_dir_prefix = os.path.realpath(run_dir) + os.sep
    absolute_specs = [str(Path(repo) / spec) for spec in specs]
    return [spec for spec in absolute_specs if os.path.realpath(spec).startswith(run_dir_prefix)]


def failure_reason(message):
    """The first line of a jest failure message that says why
    it failed, with ANSI colour codes removed."""
    lines = [ANSI_ESCAPE.sub("", line).strip() for line in message.splitlines()]
    reasons = [line for line in lines if line and not line.startswith(JEST_FAILURE_HEADING)]
    return (reasons or [NO_FAILURE_MESSAGE])[0]


def first_jest_error_line(output):
    """The line of a failed jest run's output a user acts on,
    cut to ERROR_LINE_MAX_CHARS: the first suite's load error,
    else the first failing test's `●` heading, skipping jest's
    `● Console` headings; None when jest printed neither."""
    lines = [ANSI_ESCAPE.sub("", line).strip() for line in output.splitlines()]
    non_blank_lines = [line for line in lines if line]
    load_error_lines = [
        non_blank_lines[index + 1]
        for index, line in enumerate(non_blank_lines[:-1])
        if line == JEST_SUITE_LOAD_HEADING
    ]
    failure_headings = [
        line for line in non_blank_lines
        if line.startswith(JEST_FAILURE_HEADING) and line != JEST_CONSOLE_HEADING
    ]
    error_lines = load_error_lines or failure_headings
    return error_lines[0][:ERROR_LINE_MAX_CHARS] if error_lines else None


def _failure_detail(message):
    """A failed test's message on one line: its first line, then
    the lines carrying the expected and received values, up to
    the first stack frame, with ANSI colour codes removed."""
    lines = [ANSI_ESCAPE.sub("", line).strip() for line in message.splitlines()]
    non_blank_lines = [line for line in lines if line]
    frame_indexes = [
        index for index, line in enumerate(non_blank_lines) if line.startswith(JEST_STACK_FRAME_PREFIX)
    ]
    message_lines = non_blank_lines[: (frame_indexes or [len(non_blank_lines)])[0]]
    if not message_lines:
        return NO_FAILURE_MESSAGE
    value_lines = [line for line in message_lines[1:] if line.startswith(JEST_VALUE_LINE_PREFIXES)]
    return FAILURE_LINE_SEPARATOR.join([message_lines[0], *value_lines])


def _failed_tests(result):
    """The failed entries of a suite's `assertionResults`; none
    when jest wrote none, as for a suite that never loaded."""
    assertion_results = result.get("assertionResults")
    if not isinstance(assertion_results, list):
        return []
    return [test for test in assertion_results if isinstance(test, dict) and test.get("status") == "failed"]


def _test_name(test):
    name = test.get("fullName")
    return name if isinstance(name, str) and name.strip() else NO_TEST_NAME


def _first_failure_message(test):
    messages = test.get("failureMessages")
    if not isinstance(messages, list):
        return ""
    text_messages = [message for message in messages if isinstance(message, str)]
    return (text_messages or [""])[0]


def _within_reason_bound(text):
    """`text` cut after its FAILED_TEST_REASON_MAX_WORDS-th
    word, then to FAILED_TEST_REASON_MAX_CHARS."""
    word_ends = [match.end() for match in WORD.finditer(text)]
    if len(word_ends) > FAILED_TEST_REASON_MAX_WORDS:
        text = text[: word_ends[FAILED_TEST_REASON_MAX_WORDS - 1]]
    return text[:FAILED_TEST_REASON_MAX_CHARS]


def _spec_failure_reason(result):
    """Why a failed suite failed: its failing-test count, the
    first failing test's name and what differed, within the
    reason bound; the suite's own message when no test in it
    failed."""
    failed_tests = _failed_tests(result)
    if not failed_tests:
        return failure_reason(result.get("message", ""))
    first_name = _test_name(failed_tests[0])
    heading = (
        f'test "{first_name}" failed'
        if len(failed_tests) == 1
        else f'{len(failed_tests)} tests failed, first "{first_name}"'
    )
    detail = _failure_detail(_first_failure_message(failed_tests[0]))
    return _within_reason_bound(f"{heading}: {detail}")


def failed_specs_in_jest_results(repo, results_path):
    """Each spec jest's `--json` results file reports failed,
    repo-relative, with why it failed; none when the file is
    missing or unreadable."""
    try:
        test_results = json.loads(Path(results_path).read_text())["testResults"]
    except (OSError, ValueError, KeyError, TypeError):
        return []
    failed_results = [result for result in test_results if result.get("status") == "failed"]
    return [
        {"spec": repo_relative(repo, result["name"]), "reason": _spec_failure_reason(result)}
        for result in failed_results
    ]


def every_spec_failed(repo, specs, reason):
    """Each of `specs`, repo-relative, failed for one
    `reason`."""
    return [{"spec": repo_relative(repo, spec), "reason": reason} for spec in specs]


def failed_specs_reason(failed_specs):
    """The tooling ask's reason for `failed_specs`: their count
    and the problem, never their paths, which ride in the ask's
    own `failed_specs` list."""
    count = len(failed_specs)
    noun = "spec" if count == 1 else "specs"
    return (
        f"{count} e2e or integration {noun} importing a changed file failed or could not run,"
        " so coverage counts only the specs that ran"
    )


def summed_hits(first_hits_by_file, second_hits_by_file):
    """The line hits of two runs added per file and line; None
    when neither run wrote any."""
    if first_hits_by_file is None or second_hits_by_file is None:
        return first_hits_by_file if second_hits_by_file is None else second_hits_by_file
    summed = {path: dict(hits) for path, hits in first_hits_by_file.items()}
    for path, hits in second_hits_by_file.items():
        file_hits = summed.setdefault(path, {})
        for line, count in hits.items():
            file_hits[line] = file_hits.get(line, 0) + count
    return summed
