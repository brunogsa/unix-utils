"""Blackbox CLI tests for check-sections.py.

Fixtures: each case writes its doc and template to tmp_path and
runs the checker with a private HOME and LC_ALL=C.

Usage:
  pytest scripts/tests/check-sections.test.py
"""

import os
import subprocess
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

SCRIPT = Path(__file__).parent.parent / "check-sections.py"

TEMPLATE_BODY = """# Plan: [Title]

## Technical Approach

## Threat Model

## Task Breakdown"""

APPENDIX_TEMPLATE_BODY = """# Plan: [Title]

## Technical Approach

## Threat Model

# Appendix

## Task Details

## Technical Decisions"""


NEW_SHAPE_TEMPLATE_BODY = """# Plan: [Title]

## Technical Approach

## Testable Acceptance Criteria

# Appendix

## Task Breakdown"""


def run_checker(tmp_path, *paths):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    env = with_coverage_collector_variables({"PATH": os.environ["PATH"], "LC_ALL": "C", "HOME": str(home)})
    return subprocess.run([str(SCRIPT), *map(str, paths)], capture_output=True, text=True, env=env)


def write_fixture(tmp_path, name, body):
    path = tmp_path / f"{name}.md"
    path.write_text(body + "\n")
    return path


CASES = [
    (
        "it_should_pass_when_the_doc_carries_every_template_section",
        TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\nOne worker per session.\n\n"
        "## Threat Model\n\n## Task Breakdown\n\n1. Do the thing.",
        0,
        None,
    ),
    (
        "it_should_fail_closed_when_the_docs_backtick_fence_is_left_open_at_eof",
        TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n```\nunclosed fence in the doc",
        2,
        "unclosed code fence",
    ),
    (
        "it_should_fail_closed_when_the_docs_tilde_fence_is_left_open_at_eof",
        TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n~~~\nunclosed fence in the doc",
        2,
        None,
    ),
    (
        "it_should_fail_and_name_the_section_when_one_is_missing",
        TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n## Task Breakdown",
        1,
        "## Threat Model",
    ),
    (
        "it_should_pass_when_a_section_body_is_only_an_na_line",
        TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n## Threat Model\n\n"
        "N/A - no new attack surface; the change is local to the planner.\n\n## Task Breakdown",
        0,
        None,
    ),
    (
        "it_should_not_let_a_fenced_heading_in_the_doc_satisfy_a_missing_section",
        TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n```markdown\n## Threat Model\n```\n\n## Task Breakdown",
        1,
        "## Threat Model",
    ),
    (
        "it_should_not_let_a_tilde_fenced_heading_in_the_doc_satisfy_a_missing_section",
        TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n~~~markdown\n## Threat Model\n~~~\n\n## Task Breakdown",
        1,
        "## Threat Model",
    ),
    (
        "it_should_ignore_a_fenced_heading_in_the_template",
        "# Plan: [Title]\n\n## Technical Approach\n\n```markdown\n## Illustrative Example Only\n```\n\n## Task Breakdown",
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n## Task Breakdown",
        0,
        None,
    ),
    (
        "it_should_pass_when_the_doc_adds_a_section_the_template_lacks",
        TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n## Threat Model\n\n## Task Breakdown\n\n## Rollout Notes",
        0,
        None,
    ),
    (
        "it_should_report_a_usage_error_when_the_template_defines_no_sections",
        "# Plan: [Title]\n\nNo sections here at all.",
        "# Plan: Parallel sessions\n\n## Technical Approach",
        2,
        "no '## ' sections",
    ),
    (
        "it_should_pass_when_the_doc_places_every_section_on_the_templates_side_of_appendix",
        APPENDIX_TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n## Threat Model\n\n# Appendix\n\n"
        "## Task Details\n\n## Technical Decisions",
        0,
        None,
    ),
    (
        "it_should_fail_when_the_template_has_an_appendix_but_the_doc_has_none",
        APPENDIX_TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n## Threat Model\n\n"
        "## Task Details\n\n## Technical Decisions",
        1,
        "# Appendix",
    ),
    (
        "it_should_fail_when_an_appendix_only_section_sits_on_the_body_side_in_the_doc",
        APPENDIX_TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n## Threat Model\n\n## Task Details\n\n"
        "# Appendix\n\n## Technical Decisions",
        1,
        "## Task Details",
    ),
    (
        "it_should_fail_when_a_body_only_section_sits_on_the_appendix_side_in_the_doc",
        APPENDIX_TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Threat Model\n\n# Appendix\n\n## Technical Approach\n\n"
        "## Task Details\n\n## Technical Decisions",
        1,
        "## Technical Approach",
    ),
    (
        "it_should_pass_as_today_when_the_template_has_no_appendix_boundary",
        TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Task Breakdown\n\n## Technical Approach\n\n## Threat Model",
        0,
        None,
    ),
    (
        "it_should_not_let_a_heading_quoted_inside_a_longer_backtick_fence_satisfy_a_missing_section",
        TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n````markdown\n```mermaid\n## Threat Model\n```\n````\n\n"
        "## Task Breakdown",
        1,
        "## Threat Model",
    ),
    (
        "it_should_not_let_a_heading_quoted_inside_a_longer_tilde_fence_satisfy_a_missing_section",
        TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n~~~~markdown\n~~~\n## Threat Model\n~~~\n~~~~\n\n"
        "## Task Breakdown",
        1,
        "## Threat Model",
    ),
    (
        "it_should_not_close_a_fence_on_an_inner_line_that_carries_an_info_string",
        TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n```markdown\n```mermaid\n## Threat Model\n```\n\n"
        "## Task Breakdown",
        1,
        "## Threat Model",
    ),
    (
        "it_should_still_see_a_real_section_after_a_longer_fence_quoting_a_shorter_opener",
        TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n````markdown\n```mermaid\n````\n\n"
        "## Threat Model\n\n## Task Breakdown",
        0,
        None,
    ),
    (
        "it_should_pass_a_plan_fixture_with_no_test_design_verification_or_verification_per_tac_section",
        NEW_SHAPE_TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n## Testable Acceptance Criteria\n\n"
        "# Appendix\n\n## Task Breakdown\n\n### 1. Wire the gate",
        0,
        None,
    ),
    (
        "it_should_fail_a_plan_that_keeps_task_breakdown_above_the_appendix_line",
        NEW_SHAPE_TEMPLATE_BODY,
        "# Plan: Parallel sessions\n\n## Technical Approach\n\n## Testable Acceptance Criteria\n\n"
        "## Task Breakdown\n\n### 1. Wire the gate\n\n# Appendix",
        1,
        "## Task Breakdown is in the body but the template places it in the appendix",
    ),
]


@pytest.mark.parametrize(
    ("template_body", "doc_body", "expected_exit", "needle"),
    [case[1:] for case in CASES],
    ids=[case[0] for case in CASES],
)
def test_check_sections(tmp_path, template_body, doc_body, expected_exit, needle):
    template = write_fixture(tmp_path, "template", template_body)
    doc = write_fixture(tmp_path, "doc", doc_body)
    result = run_checker(tmp_path, doc, template)
    assert result.returncode == expected_exit, result.stderr
    if needle is not None:
        assert needle in result.stderr


def test_should_report_a_usage_error_on_the_wrong_argument_count(tmp_path):
    template = write_fixture(tmp_path, "template", TEMPLATE_BODY)
    result = run_checker(tmp_path, template)
    assert result.returncode == 2
    assert "usage:" in result.stderr


def test_should_report_a_usage_error_when_a_file_is_missing(tmp_path):
    template = write_fixture(tmp_path, "template", TEMPLATE_BODY)
    result = run_checker(tmp_path, tmp_path / "does-not-exist.md", template)
    assert result.returncode == 2
    assert "file not found" in result.stderr
