"""Blackbox CLI tests for check-sections.py.

Fixtures: each case writes its doc and template to tmp_path and
runs the checker with a private HOME and LC_ALL=C.

Usage:
  pytest scripts/tests/check-sections.test.py
"""

from pathlib import Path

import pytest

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
    "case",
    [case[1:] for case in CASES],
    ids=[case[0] for case in CASES],
)
def test_check_sections(tmp_path, case, run_checker_subprocess):
    template_body, doc_body, expected_exit, needle = case
    template = write_fixture(tmp_path, "template", template_body)
    doc = write_fixture(tmp_path, "doc", doc_body)
    result = run_checker_subprocess(SCRIPT, doc, template)
    assert result.returncode == expected_exit, result.stderr
    if needle is not None:
        assert needle in result.stderr


ARCHITECTURE = "Technical Approach & High Level Architecture"
GENERAL_FLOW = "General Flow"
DIAGRAM = "```mermaid\nflowchart TD\n    Input --> Validation\n```"
DIAGRAM_TEMPLATE = (
    f"# Plan: [Title]\n\n## {ARCHITECTURE}\n\n## {GENERAL_FLOW}\n\n# Appendix\n\n## Task Details"
)


@pytest.mark.parametrize(
    "architecture,flow,missing_sections",
    [
        pytest.param("Architecture prose.", "Flow prose.", (ARCHITECTURE, GENERAL_FLOW),
                     id="rejects_both_missing_diagrams_even_with_an_appendix_diagram"),
        pytest.param(DIAGRAM, "Flow prose.", (GENERAL_FLOW,),
                     id="rejects_only_the_missing_general_flow_diagram"),
        pytest.param(f"Architecture prose.\n\n{DIAGRAM}", DIAGRAM, (ARCHITECTURE,),
                     id="rejects_a_diagram_after_architecture_prose"),
        pytest.param(DIAGRAM, f"````markdown\n{DIAGRAM}\n````", (GENERAL_FLOW,),
                     id="rejects_a_mermaid_example_inside_another_fence"),
        pytest.param("```python\nvalidate(input)\n```", DIAGRAM, (ARCHITECTURE,),
                     id="rejects_an_unrelated_code_fence"),
        pytest.param(DIAGRAM, "```mermaid\n  \n```", (GENERAL_FLOW,),
                     id="rejects_an_empty_mermaid_diagram"),
        pytest.param("N/A -   ", DIAGRAM, (ARCHITECTURE,),
                     id="rejects_na_without_a_reason"),
        pytest.param(DIAGRAM, "N/A", (GENERAL_FLOW,),
                     id="rejects_bare_na"),
        pytest.param(DIAGRAM, "N/A - No workflow change.\n\nAdditional prose.", (GENERAL_FLOW,),
                     id="rejects_na_mixed_with_prose"),
        pytest.param(f"### Overview\n\n{DIAGRAM}", DIAGRAM.replace("```", "~~~"), (),
                     id="accepts_leading_diagrams_after_overview_or_blank_lines"),
        pytest.param("N/A - No architecture change.\n\n---", DIAGRAM, (),
                     id="accepts_architecture_na_with_a_trailing_separator"),
        pytest.param(DIAGRAM, "N/A - No workflow change.", (),
                     id="accepts_general_flow_na_independently"),
    ],
)
def test_plan_requires_leading_diagrams(tmp_path, run_checker_subprocess, architecture, flow, missing_sections):
    template = write_fixture(tmp_path, "template", DIAGRAM_TEMPLATE)
    doc = write_fixture(
        tmp_path, "doc",
        f"# Plan: Parallel sessions\n\n## {ARCHITECTURE}\n\n{architecture}\n\n"
        f"## {GENERAL_FLOW}\n\n{flow}\n\n# Appendix\n\n## Task Details\n\n{DIAGRAM}",
    )
    result = run_checker_subprocess(SCRIPT, doc, template)
    assert result.returncode == (1 if missing_sections else 0), result.stderr
    for section in (ARCHITECTURE, GENERAL_FLOW):
        assert (section in result.stderr) == (section in missing_sections), result.stderr


@pytest.mark.parametrize("title", ["# Spec: [Title]", "# Document"])
def test_non_plan_templates_allow_prose_in_the_diagram_sections(tmp_path, run_checker_subprocess, title):
    template = write_fixture(tmp_path, "template", f"{title}\n\n## {ARCHITECTURE}\n\n## {GENERAL_FLOW}")
    doc = write_fixture(tmp_path, "doc", f"{title}\n\n## {ARCHITECTURE}\n\nProse.\n\n## {GENERAL_FLOW}\n\nProse.")
    result = run_checker_subprocess(SCRIPT, doc, template)
    assert result.returncode == 0, result.stderr


def test_plan_does_not_require_diagrams_in_sections_omitted_from_the_template(tmp_path, run_checker_subprocess):
    template = write_fixture(tmp_path, "template", f"# Plan: [Title]\n\n## {ARCHITECTURE}")
    doc = write_fixture(
        tmp_path, "doc",
        f"# Plan: Parallel sessions\n\n## {ARCHITECTURE}\n\n{DIAGRAM}\n\n## {GENERAL_FLOW}\n\nFlow prose.",
    )
    result = run_checker_subprocess(SCRIPT, doc, template)
    assert result.returncode == 0, result.stderr


def test_should_report_a_usage_error_on_the_wrong_argument_count(tmp_path, run_checker_subprocess):
    template = write_fixture(tmp_path, "template", TEMPLATE_BODY)
    result = run_checker_subprocess(SCRIPT, template)
    assert result.returncode == 2
    assert "usage:" in result.stderr


def test_should_report_a_usage_error_when_a_file_is_missing(tmp_path, run_checker_subprocess):
    template = write_fixture(tmp_path, "template", TEMPLATE_BODY)
    result = run_checker_subprocess(SCRIPT, tmp_path / "does-not-exist.md", template)
    assert result.returncode == 2
    assert "file not found" in result.stderr
