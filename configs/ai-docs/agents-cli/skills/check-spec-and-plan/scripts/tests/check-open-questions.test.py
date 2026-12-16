"""Blackbox CLI tests for check-open-questions.py.

Fixtures: each case writes its docs to tmp_path and runs the
checker with a private HOME and LC_ALL=C.

Usage:
  pytest scripts/tests/check-open-questions.test.py
"""

import os
import subprocess
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

SCRIPT = Path(__file__).parent.parent / "check-open-questions.py"


def run_checker(tmp_path, *args):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = with_coverage_collector_variables({"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)})
    return subprocess.run([str(SCRIPT), *map(str, args)], capture_output=True, text=True, env=env)


def write_section(tmp_path, name, body):
    path = tmp_path / f"{name}.md"
    path.write_text(f"## Open Questions\n\n{body}\n")
    return path


def write_raw(tmp_path, text):
    path = tmp_path / "doc.md"
    path.write_text(text)
    return path


SECTION_CASES = [
    ("it_should_pass_when_the_plans_open_questions_section_reads_none", "None", 0),
    (
        "it_should_ignore_a_question_marker_quoted_inside_a_fenced_code_block",
        "None\n\nThe template writes its placeholder as:\n\n```markdown\n- **QUESTION:** ... ?\n```",
        0,
    ),
    (
        "it_should_ignore_a_question_marker_quoted_inside_a_tilde_fenced_code_block",
        "None\n\nThe template writes its placeholder as:\n\n~~~markdown\n- **QUESTION:** ... ?\n~~~",
        0,
    ),
    (
        "it_should_ignore_a_question_marker_quoted_inside_a_longer_fence_after_an_inner_opener",
        "None\n\nThe template writes its placeholder as:\n\n````markdown\n```markdown\n- **QUESTION:** ... ?\n````",
        0,
    ),
    (
        "it_should_ignore_a_question_marker_after_an_inner_bare_line_inside_a_longer_fence",
        "None\n\nThe template writes its placeholder as:\n\n````markdown\n```\n- **QUESTION:** ... ?\n````",
        0,
    ),
    (
        "it_should_ignore_a_question_marker_after_an_inner_info_string_line_inside_a_same_length_fence",
        "None\n\nThe template writes its placeholder as:\n\n```\n```markdown\n- **QUESTION:** ... ?\n```",
        0,
    ),
    (
        "it_should_ignore_a_question_marker_inside_a_tab_indented_fence_under_a_list_item",
        "- The template writes its placeholder as:\n\t```md\n\t- **QUESTION:** ... ?\n\t```",
        0,
    ),
    (
        "it_should_ignore_a_question_marker_inside_a_space_indented_tilde_fence_under_a_list_item",
        "- The template writes its placeholder as:\n  ~~~md\n  - **QUESTION:** ... ?\n  ~~~",
        0,
    ),
    (
        "it_should_count_a_question_marker_after_a_form_feed_led_marker_line_because_a_form_feed_is_not_indentation",
        "\f```\n- **QUESTION:** which cache backend? ?\n\f```",
        1,
    ),
]


@pytest.mark.parametrize(("body", "expected_exit"), [c[1:] for c in SECTION_CASES], ids=[c[0] for c in SECTION_CASES])
def test_open_questions_section(tmp_path, body, expected_exit):
    result = run_checker(tmp_path, write_section(tmp_path, "doc", body))
    assert result.returncode == expected_exit, result.stderr


RAW_CASES = [
    (
        "it_should_pass_trivially_when_the_document_has_no_open_questions_section",
        "## Some Other Section\n\nbody\n",
        0,
    ),
    (
        "it_should_not_read_a_question_marker_from_a_later_section",
        "## Open Questions\n\nNone\n\n## Risks\n\n- **QUESTION:** stray marker outside the section ?\n",
        0,
    ),
    (
        "it_should_fail_closed_when_a_backtick_fence_is_left_open_at_eof",
        "## Open Questions\n\n```\n- **QUESTION:** still open?\n## Next\n",
        2,
    ),
    (
        "it_should_fail_closed_when_a_tilde_fence_is_left_open_at_eof",
        "## Open Questions\n\n~~~~~~~~~~~~\n- **QUESTION:** still open?\n## Next\n",
        2,
    ),
    (
        "it_should_fail_closed_when_a_column_zero_fence_is_left_open_in_a_later_section",
        "## Open Questions\nNone\n## Next\n~~~\ntext\n",
        2,
    ),
    (
        "it_should_pass_when_the_section_is_clean_and_an_indented_fence_is_left_open_in_another_section",
        "# P\n\n## Open Questions\n\nNone\n\n## Other\n\n  ```\nunclosed\n",
        0,
    ),
    (
        "it_should_pass_when_the_section_is_clean_and_an_indented_fence_is_left_open_right_after_it",
        "## Open Questions\nNone\n## Next\n  ~~~\n  text\n",
        0,
    ),
]


@pytest.mark.parametrize(("text", "expected_exit"), [c[1:] for c in RAW_CASES], ids=[c[0] for c in RAW_CASES])
def test_raw_document(tmp_path, text, expected_exit):
    result = run_checker(tmp_path, write_raw(tmp_path, text))
    assert result.returncode == expected_exit, result.stderr


UNCLOSED_FENCE_CASES = [
    (
        "it_should_name_the_plan_path_and_its_file_line_when_an_indented_fence_is_left_open",
        "# P\n\n## Open Questions\n\n  ```\nunclosed\n",
        5,
    ),
    (
        "it_should_name_the_file_line_of_an_unclosed_indented_tilde_fence_when_the_heading_has_no_blank_line_after_it",
        "# Plan\n\n## Open Questions\nprose\n  ~~~md\n  **QUESTION:** Example?\n",
        5,
    ),
    (
        "it_should_name_the_plan_path_when_an_indented_fence_opened_in_the_section_only_closes_in_a_later_section",
        "## Open Questions\n\n  ```\nx\n## Next\n\n  ```\n",
        3,
    ),
]


@pytest.mark.parametrize(
    ("text", "line"), [c[1:] for c in UNCLOSED_FENCE_CASES], ids=[c[0] for c in UNCLOSED_FENCE_CASES]
)
def test_unclosed_indented_fence(tmp_path, text, line):
    fixture = write_raw(tmp_path, text)
    result = run_checker(tmp_path, fixture)
    assert result.returncode == 2
    assert result.stderr.rstrip("\n") == f"error: unclosed code fence opened at line {line} in {fixture}"


def test_should_fail_when_a_question_marker_survives_in_the_plan(tmp_path):
    fixture = write_section(tmp_path, "unsettled", "- **QUESTION:** which cache backend? ?")
    result = run_checker(tmp_path, fixture)
    assert result.returncode == 1
    assert result.stderr != ""


def test_should_fail_when_the_plan_is_settled_but_the_spec_still_holds_a_question(tmp_path):
    plan = write_section(tmp_path, "plan-settled", "None")
    spec = write_section(tmp_path, "spec-unsettled", "- **QUESTION:** is the retry budget per call or per request? ?")
    result = run_checker(tmp_path, plan, spec)
    assert result.returncode == 1


def test_should_report_a_usage_error_when_the_named_file_is_missing(tmp_path):
    result = run_checker(tmp_path, tmp_path / "absent.md")
    assert result.returncode == 2


def test_should_print_its_usage_on_stdout_and_exit_zero_when_asked_for_help(tmp_path):
    result = run_checker(tmp_path, "-h")
    assert result.returncode == 0
    assert result.stdout.split(" ", 1)[0] == "Usage:"
