"""Blackbox CLI tests for check-coverage-checklists.py.

Fixtures use a small custom taxonomy, not the real
coverage-taxonomy.md: a fixture built on the shared file would
fail with false "missing row" errors after any edit to its row
list.

Usage:
  pytest scripts/tests/check-coverage-checklists.test.py
"""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "check-coverage-checklists.py"

TAXONOMY = """## Corner cases (data-shape boundaries)

- empty / single / many
- null / undefined / missing

## Failure modes (adverse interactions and dependencies)

- validation error (4xx)
- downstream timeout / never-responds

### Async delivery (event/message consumers)

- duplicate delivery (at-least-once redelivery)

## Classification note

Unrelated trailing note, not a row.
"""

COMPLETE_FAILURE_BODY = (
    "- validation error (4xx): covered (UTAC-3)\n"
    "- downstream timeout / never-responds: N/A - irrelevant\n"
    "- duplicate delivery (at-least-once redelivery): N/A - irrelevant"
)

SPEC_NO_APPENDIX = (
    "## Testable Acceptance Criteria\n\n### UTAC-1: When a request arrives, the system shall respond\n\n"
    "- **When** a request arrives\n- **Then** it succeeds\n"
)

QUOTED_ROW_TAIL = "\n\n- null / undefined / missing: N/A - irrelevant"


def spec_text(boundary_body, failure_body):
    return (
        "## Testable Acceptance Criteria\n\n"
        "### UTAC-1: When a request arrives, the system shall respond\n\n"
        "- **When** a request arrives\n- **Then** it succeeds\n\n"
        "# Appendix\n\n## Coverage Checklists\n\n"
        f"### Boundary checklist\n\n{boundary_body}\n\n"
        f"### Failure category checklist\n\n{failure_body}\n"
    )


@pytest.fixture
def taxonomy_file(tmp_path):
    return write(tmp_path, "taxonomy.md", TAXONOMY)


@pytest.fixture
def run_checker(checker_from_spec, taxonomy_file):
    spec = importlib.util.spec_from_file_location("check-coverage-checklists", SCRIPT)
    check = checker_from_spec(spec)

    def run(document, taxonomy=None):
        return check(document, taxonomy if taxonomy is not None else taxonomy_file)

    return run


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text)
    return path


LONG_PROSE = "\n".join(
    f"Rollout note {i}: the legacy consumer keeps draining its backlog meanwhile." for i in range(1, 3001)
)

SPEC_CASES = [
    (
        "it_should_pass_when_both_checklists_instantiate_every_taxonomy_row",
        spec_text(
            "- empty / single / many: covered (UTAC-2)\n- null / undefined / missing: N/A - irrelevant",
            COMPLETE_FAILURE_BODY,
        ),
        0,
    ),
    (
        "it_should_pass_when_the_whole_checklist_opt_out_marker_is_used",
        spec_text(
            "**DECISION:** Skip boundary checklist because this is a one-line config change.", COMPLETE_FAILURE_BODY
        ),
        0,
    ),
    ("it_should_pass_trivially_when_the_spec_has_no_checklist_block_at_all", SPEC_NO_APPENDIX, 0),
    (
        "it_should_not_count_a_row_quoted_inside_a_longer_fence_after_an_inner_opener",
        spec_text(
            "Example format:\n\n````markdown\n```markdown\n- empty / single / many: covered (UTAC-2)\n````"
            + QUOTED_ROW_TAIL,
            COMPLETE_FAILURE_BODY,
        ),
        1,
    ),
    (
        "it_should_not_count_a_row_quoted_after_an_inner_bare_line_inside_a_longer_fence",
        spec_text(
            "Example format:\n\n````markdown\n```\n- empty / single / many: covered (UTAC-2)\n````" + QUOTED_ROW_TAIL,
            COMPLETE_FAILURE_BODY,
        ),
        1,
    ),
    (
        "it_should_fail_closed_when_a_backtick_fence_is_left_open_at_eof",
        "## Testable Acceptance Criteria\n\n```\nunclosed fence in the spec\n",
        2,
    ),
    (
        "it_should_fail_closed_when_a_tilde_fence_is_left_open_at_eof",
        "## Testable Acceptance Criteria\n\n~~~\nunclosed fence in the spec\n",
        2,
    ),
    (
        "it_should_pass_when_the_whole_checklist_opt_out_marker_is_followed_by_a_very_long_explanation",
        spec_text(
            "**DECISION:** Skip boundary checklist because this is a one-line config change.\n\n" + LONG_PROSE,
            COMPLETE_FAILURE_BODY,
        ),
        0,
    ),
    (
        "it_should_not_read_an_indented_row_under_a_bullet_as_a_checklist_row",
        spec_text(
            "- empty / single / many: covered (UTAC-2)\n  ~~~md\n  - null / undefined / missing: covered (UTAC-9)\n"
            "  ~~~\n- null / undefined / missing: N/A - optional",
            COMPLETE_FAILURE_BODY,
        ),
        0,
    ),
    (
        "it_should_fail_closed_when_a_fence_is_left_open_in_a_section_after_the_checklists",
        spec_text(
            "- empty / single / many: covered (UTAC-2)\n- null / undefined / missing: N/A - irrelevant",
            COMPLETE_FAILURE_BODY,
        )
        + "\n## Later\n~~~\ntext\n",
        2,
    ),
]


@pytest.mark.parametrize(("text", "expected_exit"), [c[1:] for c in SPEC_CASES], ids=[c[0] for c in SPEC_CASES])
def test_spec_exit_code(tmp_path, text, expected_exit, run_checker):
    result = run_checker(write(tmp_path, "spec.md", text))
    assert result.returncode == expected_exit, result.stderr


@pytest.mark.parametrize(
    "boundary_body",
    [
        "- empty / single / many: covered (UTAC-2)",
        "- empty / single / many: covered (UTAC-2)\n- null / undefined / missing: sometimes",
    ],
    ids=[
        "it_should_fail_when_one_taxonomy_row_is_missing_from_a_checklist",
        "it_should_fail_when_a_row_has_malformed_grammar",
    ],
)
def test_should_fail_with_a_diagnostic(tmp_path, boundary_body, run_checker):
    result = run_checker(write(tmp_path, "spec.md", spec_text(boundary_body, COMPLETE_FAILURE_BODY)))
    assert result.returncode == 1
    assert result.stderr != ""


@pytest.mark.parametrize(
    "fence",
    [("```markdown", "```"), ("~~~markdown", "~~~")],
    ids=[
        "it_should_not_count_a_row_quoted_inside_a_fenced_code_block",
        "it_should_not_count_a_row_quoted_inside_a_tilde_fenced_code_block",
    ],
)
def test_should_not_count_a_row_quoted_inside_a_fence(tmp_path, fence, run_checker):
    opener, closer = fence
    boundary = f"Example format:\n\n{opener}\n- empty / single / many: covered (UTAC-2)\n{closer}" + QUOTED_ROW_TAIL
    result = run_checker(write(tmp_path, "spec.md", spec_text(boundary, COMPLETE_FAILURE_BODY)))
    assert result.returncode == 1
    assert "missing: empty / single / many" in result.stderr


def test_should_report_a_usage_error_when_the_spec_file_is_missing(tmp_path, run_checker_subprocess, taxonomy_file):
    assert run_checker_subprocess(SCRIPT, tmp_path / "absent.md", taxonomy_file).returncode == 2


@pytest.mark.parametrize(
    ("taxonomy_text", "section"),
    [
        ("## Corner cases\n\nNo rows yet.\n\n## Failure modes\n\n- validation error (4xx)\n", "Corner cases"),
        ("## Corner cases\n\n- empty / single / many\n", "Failure modes"),
    ],
    ids=[
        "it_should_exit_two_when_the_taxonomy_lists_no_corner_case_rows",
        "it_should_exit_two_when_the_taxonomy_has_no_failure_modes_section",
    ],
)
def test_should_exit_two_naming_a_taxonomy_section_with_no_rows(tmp_path, taxonomy_text, section, run_checker):
    taxonomy = write(tmp_path, "custom-taxonomy.md", taxonomy_text)
    spec = write(
        tmp_path,
        "spec.md",
        spec_text("- empty / single / many: covered (UTAC-2)", "- validation error (4xx): covered (UTAC-3)"),
    )
    result = run_checker(spec, taxonomy)
    assert result.returncode == 2
    assert result.stderr.rstrip("\n") == (
        f"error: coverage taxonomy {taxonomy} lists no '- ' rows under its '## {section}' section"
    )


def test_should_exit_two_when_the_taxonomy_file_is_empty_even_for_a_spec_with_no_checklists(tmp_path, run_checker_subprocess):
    taxonomy = write(tmp_path, "empty-taxonomy.md", "")
    result = run_checker_subprocess(SCRIPT, write(tmp_path, "spec.md", SPEC_NO_APPENDIX), taxonomy)
    assert result.returncode == 2


def test_should_exit_two_when_the_taxonomy_file_is_missing(tmp_path, run_checker_subprocess):
    result = run_checker_subprocess(SCRIPT, write(tmp_path, "spec.md", SPEC_NO_APPENDIX), tmp_path / "absent-taxonomy.md")
    assert result.returncode == 2


def test_should_not_require_a_row_the_taxonomy_only_quotes_inside_a_fence(tmp_path, run_checker_subprocess):
    taxonomy = write(
        tmp_path,
        "fenced-taxonomy.md",
        "## Corner cases\n\n- empty / single / many\n\n```md\n- quoted example row\n```\n\n"
        "## Failure modes\n\n- validation error (4xx)\n",
    )
    spec = write(
        tmp_path,
        "spec.md",
        spec_text("- empty / single / many: covered (UTAC-2)", "- validation error (4xx): covered (UTAC-3)"),
    )
    assert run_checker_subprocess(SCRIPT, spec, taxonomy).returncode == 0


def test_should_name_an_unrecognized_row_and_a_duplicated_row(tmp_path, run_checker_subprocess, taxonomy_file):
    boundary = (
        "- empty / single / many: covered (UTAC-2)\n- empty / single / many: covered (UTAC-4)\n"
        "- null / undefined / missing: N/A - irrelevant\n- invented row: covered (UTAC-5)"
    )
    result = run_checker_subprocess(SCRIPT, write(tmp_path, "spec.md", spec_text(boundary, COMPLETE_FAILURE_BODY)), taxonomy_file)
    assert result.returncode == 1
    assert result.stderr.rstrip("\n") == (
        "  - extra (instantiated 2 times): empty / single / many\n"
        "  - extra (unrecognized row): invented row: covered (UTAC-5)\n"
        "FAIL: boundary checklist has violations (above)."
    )
