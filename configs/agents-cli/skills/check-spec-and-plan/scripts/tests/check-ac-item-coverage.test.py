"""Blackbox CLI tests for check-ac-item-coverage.py.

Fixtures: each test writes its own spec to tmp_path, built from
the spec template's Testable Acceptance Criteria shape: an
`**E<n>:**` list under Corner cases, an `**F<n>:**` list under
Failure modes, and a `**Covers:**` line under each corner and
failure AC.

Usage:
  pytest scripts/tests/check-ac-item-coverage.test.py
"""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "check-ac-item-coverage.py"

HAPPY = f"### Happy Path\n\n#### UTAC-{1}: When the operator exports a batch, the system shall stream a CSV\n\n"
LEGEND = "<details>\n<summary>How evidence is scored</summary>\n\n| Score | What we have |\n|---|---|\n| 1/7 | Someone says it works. |\n\n</details>\n\n"


def corner(items, acs):
    return "### Corner Cases\n\n" + items + "\n" + acs


def failure(items, acs):
    return "### Failure Scenarios\n\n" + items + "\n" + acs


def ac(number, covers=None):
    covers_line = f"**Covers:** {covers}\n" if covers is not None else ""
    return (
        f"#### UTAC-{number}: When the batch hits case {number}, the system shall answer it\n"
        f"{covers_line}<details>\n<summary>Scenario</summary>\n\n- **Given** a batch\n\n</details>\n\n"
    )


def spec_text(corner_part, failure_part):
    return (
        "# Export batches\n\n## Testable Acceptance Criteria\n\n"
        + LEGEND + HAPPY + failure_part + corner_part + "## Open Questions\n\nNone.\n"
    )


def write_spec(tmp_path, text):
    spec = tmp_path / "spec_export.md"
    spec.write_text(text)
    return spec


@pytest.fixture
def run_checker(checker_from_spec):
    spec = importlib.util.spec_from_file_location("check-ac-item-coverage", SCRIPT)
    return checker_from_spec(spec)


def run_checker_cli(*paths):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, paths)], capture_output=True, text=True)


EDGE_ITEMS = "- **E1:** an empty batch\n"
EDGE_ACS = ac(2, "E1")


# Happy cases


def test_should_pass_when_every_edge_and_failure_item_is_cited_by_an_acceptance_criterion(tmp_path):
    spec = write_spec(
        tmp_path,
        spec_text(
            corner(EDGE_ITEMS, EDGE_ACS),
            failure("- **F1:** the row cap is exceeded\n- **F2:** the disk is full\n", ac(3, "F1, F2")),
        ),
    )
    result = run_checker_cli(spec)
    assert (result.returncode, result.stdout) == (0, ""), result.stderr


def test_should_pass_an_item_no_criterion_cites_when_it_is_marked_not_applicable_with_a_reason(tmp_path, run_checker):
    spec = write_spec(
        tmp_path,
        spec_text(
            corner(EDGE_ITEMS, EDGE_ACS),
            failure("- **F1:** the row cap is exceeded\n- **F2:** N/A - the export never writes to disk\n", ac(3, "F1")),
        ),
    )
    result = run_checker(spec)
    assert (result.returncode, result.stdout) == (0, ""), result.stderr


def test_should_ignore_item_and_covers_shapes_inside_a_fenced_block(tmp_path, run_checker):
    fenced = "```\n- **F9:** quoted example item\n```\n\n"
    spec = write_spec(
        tmp_path,
        spec_text(corner(EDGE_ITEMS, EDGE_ACS), failure("- **F1:** the row cap is exceeded\n" + fenced, ac(3, "F1"))),
    )
    result = run_checker(spec)
    assert (result.returncode, result.stdout) == (0, ""), result.stderr


# Failure scenarios


def test_should_fail_naming_a_failure_item_that_no_criterion_cites_and_is_not_marked_not_applicable(tmp_path):
    spec = write_spec(
        tmp_path,
        spec_text(
            corner(EDGE_ITEMS, EDGE_ACS),
            failure("- **F1:** the row cap is exceeded\n- **F2:** the disk is full\n", ac(3, "F1")),
        ),
    )
    result = run_checker_cli(spec)
    assert result.returncode == 1
    assert "F2" in result.stdout
    assert "F1" not in result.stdout


def test_should_fail_an_item_marked_not_applicable_without_a_reason(tmp_path, run_checker):
    spec = write_spec(
        tmp_path,
        spec_text(
            corner(EDGE_ITEMS + "- **E2:** N/A\n", EDGE_ACS),
            failure("- **F1:** the row cap is exceeded\n", ac(3, "F1")),
        ),
    )
    result = run_checker(spec)
    assert result.returncode == 1
    assert "E2" in result.stdout


def test_should_read_corner_and_failure_user_criteria_with_their_covers_lines(tmp_path, run_checker):
    spec = write_spec(
        tmp_path,
        spec_text(
            corner(EDGE_ITEMS, EDGE_ACS + ac(4)),
            failure("- **F1:** the row cap is exceeded\n", ac(3, "F1") + ac(5)),
        ),
    )
    result = run_checker(spec)
    assert result.returncode == 1
    assert "UTAC-4 (corner case) has no **Covers:** line" in result.stdout
    assert "UTAC-5 (failure mode) has no **Covers:** line" in result.stdout
    assert "UTAC-2" not in result.stdout
    assert "UTAC-3" not in result.stdout


def test_should_fail_a_corner_case_criterion_with_no_covers_line(tmp_path, run_checker):
    spec = write_spec(
        tmp_path,
        spec_text(
            corner(EDGE_ITEMS, EDGE_ACS + ac(4)),
            failure("- **F1:** the row cap is exceeded\n", ac(3, "F1")),
        ),
    )
    result = run_checker(spec)
    assert result.returncode == 1
    assert "UTAC-4" in result.stdout


def test_should_fail_a_failure_mode_criterion_that_cites_only_an_edge_item(tmp_path, run_checker):
    spec = write_spec(
        tmp_path,
        spec_text(
            corner(EDGE_ITEMS, EDGE_ACS),
            failure("- **F1:** the row cap is exceeded\n", ac(3, "F1") + ac(5, "E1")),
        ),
    )
    result = run_checker(spec)
    assert result.returncode == 1
    assert "UTAC-5" in result.stdout


def test_should_fail_a_covers_line_citing_an_item_no_list_defines(tmp_path, run_checker):
    spec = write_spec(
        tmp_path,
        spec_text(
            corner(EDGE_ITEMS, EDGE_ACS),
            failure("- **F1:** the row cap is exceeded\n", ac(3, "F1, F7")),
        ),
    )
    result = run_checker(spec)
    assert result.returncode == 1
    assert "F7" in result.stdout


def test_should_fail_a_spec_whose_failure_modes_list_no_item(tmp_path, run_checker):
    spec = write_spec(tmp_path, spec_text(corner(EDGE_ITEMS, EDGE_ACS), failure("", ac(3))))
    result = run_checker(spec)
    assert result.returncode == 1
    assert "F<n>" in result.stdout


def test_should_fail_a_spec_with_no_testable_acceptance_criteria_section(tmp_path, run_checker):
    spec = write_spec(tmp_path, "# Spec\n\n## Background\n\n- **E1:** an empty batch\n")
    result = run_checker(spec)
    assert result.returncode == 1
    assert "## Testable Acceptance Criteria" in result.stdout


def test_should_exit_2_with_usage_when_given_no_file():
    result = run_checker_cli()
    assert result.returncode == 2
    assert "usage:" in result.stderr


def test_should_exit_2_naming_the_file_when_the_spec_is_missing(tmp_path):
    missing = tmp_path / "absent.md"
    result = run_checker_cli(missing)
    assert result.returncode == 2
    assert str(missing) in result.stderr


@pytest.fixture(params=["spec", "plan"])
def grouped_document(tmp_path, request, run_checker):
    kind = request.param
    prefix = "DTAC" if kind == "plan" else "UTAC"
    path = tmp_path / f"{kind}_export.md"
    failures = failure("- **F1:** disk is full\n", ac(3, "F1"))
    corners = corner(EDGE_ITEMS, EDGE_ACS)

    def check(happy=HAPPY, failure_part=failures, corner_part=corners):
        document = (
            "# Export batches\n\n## Testable Acceptance Criteria\n\n"
            + LEGEND + happy + failure_part + corner_part + "## Open Questions\n\nNone.\n"
        )
        path.write_text(document.replace("UTAC-", f"{prefix}-"))
        return path, run_checker(path)

    return check


def test_should_accept_criteria_under_all_three_groups(grouped_document):
    _, result = grouped_document()
    assert (result.returncode, result.stdout) == (0, "")


@pytest.mark.parametrize("empty_group", ["happy", "failure", "corner", "corner before divider", "both inventories"])
def test_should_accept_literal_none_in_an_empty_group(grouped_document, empty_group):
    empty = {
        "happy": {"happy": "### Happy Path\n\nNone\n\n"},
        "failure": {"failure_part": "### Failure Scenarios\n\nNone\n\n"},
        "corner": {"corner_part": "### Corner Cases\n\nNone\n\n"},
        "corner before divider": {"corner_part": "### Corner Cases\n\nNone\n\n---\n\n"},
        "both inventories": {
            "failure_part": "### Failure Scenarios\n\nNone\n\n",
            "corner_part": "### Corner Cases\n\nNone\n\n",
        },
    }
    _, result = grouped_document(**empty[empty_group])
    assert (result.returncode, result.stdout) == (0, "")


@pytest.mark.parametrize(
    ("overrides", "correction"),
    [
        ({"happy": ""}, "Happy Path"),
        ({"failure_part": ""}, "Failure Scenarios"),
        ({"corner_part": ""}, "Corner Cases"),
        ({"happy": HAPPY.replace("Happy Path", "Happy path")}, "Happy Path"),
        ({"happy": HAPPY.replace("### Happy Path", "#### Happy Path")}, "Happy Path"),
        ({"happy": HAPPY + "### Happy Path\n\nNone\n\n"}, "Happy Path"),
        ({"happy": ac(1) + HAPPY}, "Happy Path"),
        ({"happy": HAPPY.replace("####", "###")}, "####"),
        ({"happy": "### Happy Path\n\nNone.\n\n"}, "None"),
        ({"happy": "### Happy Path\n\nNone\n\n" + ac(1)}, "None"),
        ({"happy": "### Happy Path\n\n"}, "None"),
        ({"failure_part": "### Failure Scenarios\n\nNone\n\n" + ac(3, "F1")}, "None"),
        ({"corner_part": "### Corner Cases\n\nNone\n\n- **E1:** empty batch\n"}, "None"),
        ({"failure_part": failure("", ac(3, "F1"))}, "F<n>"),
        ({"corner_part": corner("", ac(2, "E1"))}, "E<n>"),
        ({"failure_part": failure("", ac(3, "F1") + "- **F1:** full disk\n")}, "F1"),
        ({"corner_part": corner(EDGE_ITEMS + "- **E1:** repeated batch\n", EDGE_ACS)}, "E1"),
        ({"failure_part": failure("- **E2:** wrong inventory\n- **F1:** full disk\n", ac(3, "F1"))}, "E2"),
        ({"corner_part": corner(EDGE_ITEMS + "- **F2:** wrong inventory\n", EDGE_ACS)}, "F2"),
        ({"failure_part": failure("- **F1:** full disk\n", ac(3, "F1, E1"))}, "E1"),
        ({"corner_part": corner(EDGE_ITEMS, ac(2, "E1, F1"))}, "F1"),
        ({"corner_part": corner(EDGE_ITEMS, ac(2, "E1").replace("**Covers:** E1\n", "") + "**Covers:** E1\n")}, "Covers"),
        ({"failure_part": failure("- **F1:** full disk\n", ac(3, "F1").replace("**Covers:** F1", "\n**Covers:** F1"))}, "Covers"),
        ({"happy": HAPPY.replace("### Happy Path", "### Unknown Group")}, "Happy Path"),
        ({"failure_part": "### Corner Cases\n\nNone\n\n",
          "corner_part": "### Failure Scenarios\n\nNone\n\n"}, "Failure Scenarios"),
    ],
    ids=[
        "missing-happy", "missing-failure", "missing-corner", "wrong-case", "wrong-group-level",
        "duplicate-group", "ungrouped-criterion", "historical-heading", "punctuated-none", "none-and-happy-criterion",
        "empty-group", "none-and-failure-criterion", "none-and-inventory", "missing-failure-inventory",
        "missing-corner-inventory", "inventory-after-criterion", "duplicate-definition",
        "edge-in-failure-inventory", "failure-in-edge-inventory", "cross-group-failure-covers",
        "cross-group-corner-covers", "covers-after-scenario", "blank-before-covers", "unknown-group",
        "wrong-order",
    ],
)
def test_should_report_the_document_line_and_expected_correction_for_invalid_groups(
    grouped_document, overrides, correction
):
    _, valid = grouped_document()
    assert (valid.returncode, valid.stdout) == (0, "")
    path, result = grouped_document(**overrides)
    assert result.returncode == 1
    assert any(
        line.startswith(f"{path}:") and line.split(":", 2)[1].isdigit() and correction in line
        for line in result.stdout.splitlines()
    ), result.stdout


def test_should_require_at_least_one_group_with_criteria(grouped_document):
    _, valid = grouped_document(happy="### Happy Path\n\nNone\n\n")
    assert (valid.returncode, valid.stdout) == (0, "")
    path, result = grouped_document(
        happy="### Happy Path\n\nNone\n\n",
        failure_part="### Failure Scenarios\n\nNone\n\n",
        corner_part="### Corner Cases\n\nNone\n\n",
    )
    assert result.returncode == 1
    assert str(path) in result.stdout and "None" in result.stdout


def test_should_ignore_group_inventory_and_criterion_examples_inside_fences(grouped_document):
    fenced = "```markdown\n### Failure Scenarios\n- **F9:** example\n" + ac(9, "F9") + "```\n\n"
    _, result = grouped_document(happy=HAPPY + fenced)
    assert (result.returncode, result.stdout) == (0, "")


def test_should_preserve_legacy_criterion_rename_diagnostic(grouped_document):
    legacy = "A" + "C"
    path, result = grouped_document(happy=HAPPY.replace("UTAC-", f"{legacy}-"))
    assert result.returncode == 1
    assert str(path) in result.stdout and "rename-criterion-ids.py" in result.stdout
