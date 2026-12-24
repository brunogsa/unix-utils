"""Blackbox CLI tests for check-sections.py.

Usage:
  pytest scripts/tests/check-sections.test.py
"""

import importlib.util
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


@pytest.fixture
def run_checker(checker_from_spec):
    spec = importlib.util.spec_from_file_location("check-sections", SCRIPT)
    return checker_from_spec(spec)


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
def test_check_sections(tmp_path, case, run_checker):
    template_body, doc_body, expected_exit, needle = case
    template = write_fixture(tmp_path, "template", template_body)
    doc = write_fixture(tmp_path, "doc", doc_body)
    result = run_checker(doc, template)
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
def test_plan_requires_leading_diagrams(tmp_path, run_checker, architecture, flow, missing_sections):
    template = write_fixture(tmp_path, "template", DIAGRAM_TEMPLATE)
    doc = write_fixture(
        tmp_path, "doc",
        f"# Plan: Parallel sessions\n\n## {ARCHITECTURE}\n\n{architecture}\n\n"
        f"## {GENERAL_FLOW}\n\n{flow}\n\n# Appendix\n\n## Task Details\n\n{DIAGRAM}",
    )
    result = run_checker(doc, template)
    assert result.returncode == (1 if missing_sections else 0), result.stderr
    for section in (ARCHITECTURE, GENERAL_FLOW):
        assert (section in result.stderr) == (section in missing_sections), result.stderr


@pytest.mark.parametrize("title", ["# Spec: [Title]", "# Document"])
def test_non_plan_templates_allow_prose_in_the_diagram_sections(tmp_path, run_checker, title):
    template = write_fixture(tmp_path, "template", f"{title}\n\n## {ARCHITECTURE}\n\n## {GENERAL_FLOW}")
    doc = write_fixture(tmp_path, "doc", f"{title}\n\n## {ARCHITECTURE}\n\nProse.\n\n## {GENERAL_FLOW}\n\nProse.")
    result = run_checker(doc, template)
    assert result.returncode == 0, result.stderr


def test_plan_does_not_require_diagrams_in_sections_omitted_from_the_template(tmp_path, run_checker):
    template = write_fixture(tmp_path, "template", f"# Plan: [Title]\n\n## {ARCHITECTURE}")
    doc = write_fixture(
        tmp_path, "doc",
        f"# Plan: Parallel sessions\n\n## {ARCHITECTURE}\n\n{DIAGRAM}\n\n## {GENERAL_FLOW}\n\nFlow prose.",
    )
    result = run_checker(doc, template)
    assert result.returncode == 0, result.stderr


AS_IS = "## AS-IS"
TO_BE = "## TO-BE"
ARCHITECTURE_HEADING = "### Architecture"
INTERFACES = "### Interfaces & Boundaries"
FLOW = "### General Flow"
PLAN_SHAPE_TEMPLATE = f"# Plan: [Title]\n\n{AS_IS}\n\n{TO_BE}\n\n{ARCHITECTURE_HEADING}\n\n{INTERFACES}\n\n{FLOW}"
DESIGN_HEADINGS = (AS_IS, ARCHITECTURE_HEADING, INTERFACES, FLOW)


def check_plan_shape(tmp_path, run_checker, *blocks):
    template = write_fixture(tmp_path, "template", PLAN_SHAPE_TEMPLATE)
    doc = write_fixture(tmp_path, "doc", "\n\n".join(("# Plan: Parallel sessions", *blocks)))
    return run_checker(doc, template)


@pytest.mark.parametrize(
    "blocks,invalid_heading",
    [
        pytest.param((TO_BE, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM, FLOW, DIAGRAM, AS_IS, DIAGRAM), AS_IS,
                     id="as_is_after_to_be"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, FLOW, DIAGRAM, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM), FLOW,
                     id="general_flow_before_architecture"),
        pytest.param((TO_BE, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM, FLOW, DIAGRAM), AS_IS,
                     id="missing_as_is"),
        pytest.param((AS_IS, DIAGRAM, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM, FLOW, DIAGRAM), TO_BE,
                     id="missing_to_be"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, INTERFACES, DIAGRAM, FLOW, DIAGRAM), ARCHITECTURE_HEADING,
                     id="missing_architecture"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, ARCHITECTURE_HEADING, DIAGRAM, FLOW, DIAGRAM), INTERFACES,
                     id="missing_interfaces"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, "### Architecture & Interfaces", DIAGRAM, FLOW, DIAGRAM), ARCHITECTURE_HEADING,
                     id="legacy_combined_heading"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM,
                      "### Architecture & Interfaces", DIAGRAM, FLOW, DIAGRAM), "### Architecture & Interfaces",
                     id="legacy_combined_heading_alongside_replacement_headings"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, INTERFACES, DIAGRAM, ARCHITECTURE_HEADING, DIAGRAM, FLOW, DIAGRAM), INTERFACES,
                     id="interfaces_before_architecture"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM), FLOW,
                     id="missing_general_flow"),
        pytest.param((AS_IS, DIAGRAM, AS_IS, DIAGRAM, TO_BE, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM, FLOW, DIAGRAM), AS_IS,
                     id="duplicated_as_is"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, TO_BE, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM, FLOW, DIAGRAM), TO_BE,
                     id="duplicated_to_be"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, ARCHITECTURE_HEADING, DIAGRAM, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM, FLOW, DIAGRAM), ARCHITECTURE_HEADING,
                     id="duplicated_architecture"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM, INTERFACES, DIAGRAM, FLOW, DIAGRAM), INTERFACES,
                     id="duplicated_interfaces"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM, FLOW, DIAGRAM, FLOW, DIAGRAM), FLOW,
                     id="duplicated_general_flow"),
        pytest.param((AS_IS, DIAGRAM, ARCHITECTURE_HEADING, DIAGRAM, TO_BE, INTERFACES, DIAGRAM, FLOW, DIAGRAM), ARCHITECTURE_HEADING,
                     id="architecture_under_as_is"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, ARCHITECTURE_HEADING, DIAGRAM, "## Risks", INTERFACES, DIAGRAM, FLOW, DIAGRAM), INTERFACES,
                     id="interfaces_under_risks"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM, "## Risks", FLOW, DIAGRAM), FLOW,
                     id="general_flow_under_risks"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, "#### Architecture", DIAGRAM, INTERFACES, DIAGRAM, FLOW, DIAGRAM), ARCHITECTURE_HEADING,
                     id="architecture_at_heading_level_four"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM, "## General Flow", DIAGRAM), FLOW,
                     id="general_flow_at_heading_level_two"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, f"````markdown\n{ARCHITECTURE_HEADING}\n{DIAGRAM}\n````", INTERFACES, DIAGRAM, FLOW, DIAGRAM), ARCHITECTURE_HEADING,
                     id="architecture_only_inside_fenced_example"),
        pytest.param((AS_IS, DIAGRAM, TO_BE, ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM, "# Appendix", FLOW, DIAGRAM), FLOW,
                     id="general_flow_after_appendix_boundary"),
    ],
)
def test_rejects_invalid_as_is_and_to_be_structure(tmp_path, run_checker, blocks, invalid_heading):
    result = check_plan_shape(tmp_path, run_checker, *blocks)

    assert result.returncode == 1, result.stderr
    assert invalid_heading.lstrip("# ") in result.stderr


def test_accepts_ordered_plan_sections_with_other_headings_and_a_flow_overview(tmp_path, run_checker):
    result = check_plan_shape(
        tmp_path, run_checker,
        "## Glossary", "### Terms", AS_IS, DIAGRAM, "## Constraints", TO_BE,
        ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, DIAGRAM, FLOW, "#### Overview", DIAGRAM, "#### Error paths", "Retry once.",
        "## Risks", "### Mitigations", f"````markdown\n{AS_IS}\n{FLOW}\n````",
    )

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("architecture,expected_exit", [
    pytest.param(DIAGRAM, 0, id="leading_diagram"),
    pytest.param("", 1, id="missing_diagram"),
])
def test_legacy_plan_template_requires_a_combined_architecture_and_interfaces_diagram(
    tmp_path, run_checker, architecture, expected_exit,
):
    combined_heading = "### Architecture & Interfaces"
    template = write_fixture(
        tmp_path, "template", f"# Plan: [Title]\n\n{AS_IS}\n\n{TO_BE}\n\n{combined_heading}\n\n{FLOW}",
    )
    doc = write_fixture(
        tmp_path, "doc", f"# Plan: Parallel sessions\n\n{AS_IS}\n\n{DIAGRAM}\n\n{TO_BE}\n\n"
        f"{combined_heading}\n\n{architecture}\n\n{FLOW}\n\n{DIAGRAM}",
    )
    result = run_checker(doc, template)

    assert result.returncode == expected_exit, result.stderr
    if expected_exit:
        assert combined_heading in result.stderr


@pytest.mark.parametrize("heading", [AS_IS, ARCHITECTURE_HEADING, FLOW], ids=["as_is", "architecture", "general_flow"])
@pytest.mark.parametrize(
    "body",
    [
        pytest.param("Prose only.", id="no_diagram"),
        pytest.param(f"Prose first.\n\n{DIAGRAM}", id="late_diagram"),
        pytest.param("```mermaid\n  \n```", id="empty_diagram"),
        pytest.param(f"````markdown\n{DIAGRAM}\n````", id="quoted_diagram"),
        pytest.param("N/A -   ", id="na_without_reason"),
        pytest.param("N/A - No affected system.\n\nAdditional prose.", id="na_with_prose"),
    ],
)
def test_each_plan_section_requires_its_own_leading_nonempty_diagram_or_standalone_na(
    tmp_path, run_checker, heading, body,
):
    bodies = {section: body if section == heading else DIAGRAM for section in DESIGN_HEADINGS}
    result = check_plan_shape(
        tmp_path, run_checker, AS_IS, bodies[AS_IS], TO_BE,
        ARCHITECTURE_HEADING, bodies[ARCHITECTURE_HEADING], INTERFACES, bodies[INTERFACES], FLOW, bodies[FLOW],
    )

    assert result.returncode == 1, result.stderr
    for section in bodies:
        assert (section in result.stderr) == (section == heading), result.stderr


@pytest.mark.parametrize("heading", DESIGN_HEADINGS)
def test_allows_standalone_na_independently_in_each_plan_section(tmp_path, run_checker, heading):
    bodies = {
        section: "N/A - No affected system." if section == heading else DIAGRAM
        for section in DESIGN_HEADINGS
    }
    result = check_plan_shape(
        tmp_path, run_checker, AS_IS, bodies[AS_IS], TO_BE,
        ARCHITECTURE_HEADING, bodies[ARCHITECTURE_HEADING], INTERFACES, bodies[INTERFACES], FLOW, bodies[FLOW],
    )

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("heading", DESIGN_HEADINGS)
def test_rejects_a_second_mermaid_diagram_in_the_same_design_section(tmp_path, run_checker, heading):
    bodies = {
        section: f"{DIAGRAM}\n\nExplanation.\n\n{DIAGRAM}" if section == heading else DIAGRAM
        for section in DESIGN_HEADINGS
    }
    result = check_plan_shape(
        tmp_path, run_checker, AS_IS, bodies[AS_IS], TO_BE,
        ARCHITECTURE_HEADING, bodies[ARCHITECTURE_HEADING], INTERFACES, bodies[INTERFACES], FLOW, bodies[FLOW],
    )

    assert result.returncode == 1, result.stderr
    assert heading in result.stderr


@pytest.mark.parametrize("body,expected_exit", [
    pytest.param("The API accepts validated requests.", 1, id="missing_diagram"),
    pytest.param("| Owner | Contract |\n|---|---|\n| Exporter | CSV |", 1, id="table_only"),
    pytest.param(f"{DIAGRAM}\n\nThe API accepts validated requests.", 0, id="leading_diagram"),
    pytest.param(f"The API accepts validated requests.\n\n{DIAGRAM}", 1, id="late_diagram"),
    pytest.param("```mermaid\n  \n```", 1, id="empty_diagram"),
    pytest.param("N/A -   ", 1, id="na_without_reason"),
    pytest.param("N/A - No interface change.\n\nAdditional prose.", 1, id="na_with_prose"),
])
def test_interfaces_require_a_leading_diagram_or_a_reason_why_the_section_does_not_apply(
    tmp_path, run_checker, body, expected_exit,
):
    result = check_plan_shape(
        tmp_path, run_checker, AS_IS, DIAGRAM, TO_BE,
        ARCHITECTURE_HEADING, DIAGRAM, INTERFACES, body, FLOW, DIAGRAM,
    )

    assert result.returncode == expected_exit, result.stderr
    if expected_exit:
        assert INTERFACES in result.stderr


def test_spec_with_as_is_and_to_be_headings_does_not_require_plan_diagrams(tmp_path, run_checker_subprocess):
    template = write_fixture(tmp_path, "template", PLAN_SHAPE_TEMPLATE.replace("# Plan:", "# Spec:"))
    doc = write_fixture(
        tmp_path, "doc", f"# Spec: Parallel sessions\n\n{AS_IS}\n\nExisting system.\n\n"
        f"{TO_BE}\n\n{ARCHITECTURE_HEADING}\n\nNew structure.\n\n{INTERFACES}\n\nNew interface.\n\n{FLOW}\n\nNew flow.",
    )
    result = run_checker_subprocess(SCRIPT, doc, template)

    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("kind", ["Spec", "Plan"])
@pytest.mark.parametrize("headings,expected_exit", [
    pytest.param(("## Executive Summary", "## Glossary", "## Background"), 0, id="glossary-immediately-after-summary"),
    pytest.param(("## Executive Summary", "## Background", "## Glossary"), 1, id="background-between-summary-and-glossary"),
    pytest.param(("## Glossary", "## Executive Summary", "## Background"), 1, id="glossary-before-summary"),
])
def test_glossary_must_immediately_follow_executive_summary(tmp_path, run_checker, kind, headings, expected_exit):
    template = write_fixture(tmp_path, "template", f"# {kind}: [Title]\n\n## Executive Summary\n\n## Glossary\n\n## Background")
    doc = write_fixture(tmp_path, "doc", f"# {kind}: Merged offers\n\nProd check after deploy: no\n\n" + "\n\n".join(headings))
    result = run_checker(doc, template)

    assert result.returncode == expected_exit, result.stderr
    if expected_exit:
        assert "Glossary" in result.stderr


@pytest.mark.parametrize("body,expected_exit", [
    pytest.param(DIAGRAM, 0, id="diagram-alone"),
    pytest.param(f"{DIAGRAM}\n\nExplanation follows.", 0, id="complementary-prose-after-diagram"),
    pytest.param("N/A - No workflow change.", 0, id="reason-for-no-diagram"),
    pytest.param("Prose only.", 1, id="missing-diagram"),
    pytest.param(f"Prose first.\n\n{DIAGRAM}", 1, id="late-diagram"),
    pytest.param("```mermaid\n  \n```", 1, id="empty-diagram"),
    pytest.param(f"````markdown\n{DIAGRAM}\n````", 1, id="quoted-diagram"),
    pytest.param("N/A -   ", 1, id="no-reason"),
    pytest.param("N/A - No workflow change.\n\nAdditional prose.", 1, id="reason-with-extra-prose"),
])
def test_spec_context_diagram_must_lead_or_explain_its_absence(tmp_path, run_checker, body, expected_exit):
    template = write_fixture(tmp_path, "template", "# Spec: [Title]\n\n## Context Diagram")
    doc = write_fixture(tmp_path, "doc", "# Spec: Merged offers\n\n## Context Diagram\n\n" + body)
    result = run_checker(doc, template)

    assert result.returncode == expected_exit, result.stderr
    if expected_exit:
        assert "Context Diagram" in result.stderr


@pytest.mark.parametrize("kind", ["Plan", "Spec"])
@pytest.mark.parametrize("metadata,summary,expected_exit", [
    pytest.param("Prod check after deploy: yes", "Ready.", 0, id="yes"),
    pytest.param("Prod check after deploy: no", "Ready.", 0, id="no"),
    pytest.param("", "Ready.", 1, id="missing"),
    pytest.param("Prod check after deploy: maybe", "Ready.", 1, id="undecided"),
    pytest.param("", "Prod check after deploy: no", 1, id="in_summary"),
    pytest.param("Prod check after deploy: yes", "Prod check after deploy: yes", 1, id="repeated"),
    pytest.param("```text\nProd check after deploy: no\n```", "Ready.", 1, id="quoted_only"),
    pytest.param("Prod check after deploy: yes", "```text\nProd check after deploy: no\n```", 0, id="quoted_copy"),
])
def test_production_check_choice_belongs_once_between_the_title_and_first_section(
    tmp_path, run_checker, kind, metadata, summary, expected_exit,
):
    title = f"# {kind}: Merged offers"
    template = write_fixture(tmp_path, "template", f"{title}\n\nProd check after deploy: yes|no\n\n## Executive Summary")
    doc = write_fixture(tmp_path, "doc", f"{title}\n\n{metadata}\n\n## Executive Summary\n\n{summary}")
    result = run_checker(doc, template)

    assert result.returncode == expected_exit, result.stderr
    if expected_exit:
        assert "Prod check after deploy" in result.stderr


def test_spec_does_not_require_context_diagram_when_omitted_from_template(tmp_path, run_checker):
    template = write_fixture(tmp_path, "template", "# Spec: [Title]\n\n## Executive Summary")
    doc = write_fixture(tmp_path, "doc", "# Spec: Merged offers\n\nProd check after deploy: no\n\n## Executive Summary\n\nOne offer.")
    result = run_checker(doc, template)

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
