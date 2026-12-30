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
    export_dir = tmp_path / "F1-F2"
    export_dir.mkdir()
    spec = write_spec(
        export_dir,
        spec_text(
            corner(EDGE_ITEMS, EDGE_ACS),
            failure("- **F1:** the row cap is exceeded\n- **F2:** the disk is full\n", ac(3, "F1")),
        ),
    )
    result = run_checker_cli(spec)
    assert result.returncode == 1
    diagnostics = [line.removeprefix(f"{spec}:") for line in result.stdout.splitlines()]
    assert any(": F2 " in line for line in diagnostics), diagnostics
    assert all("F1" not in line for line in diagnostics), diagnostics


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
    path = tmp_path / f"{kind}_export.md"
    failures = failure("- **F1:** disk is full\n", ac(3, "F1"))
    corners = corner(EDGE_ITEMS, EDGE_ACS)

    def check(happy=HAPPY, failure_part=failures, corner_part=corners):
        groups = happy + failure_part + corner_part
        if kind == "plan":
            document = PLAN_ONLY + DELIVERY + plan_groups(groups).replace("UTAC-", "DTAC-")
        else:
            document = "# Spec: Export batches\n\n## Testable Acceptance Criteria\n\n" + LEGEND + groups
        path.write_text(document + "## Open Questions\n\nNone.\n")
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


PLAN = "# Plan: Export batches\n\nSpec: spec_export.md\n\n## Testable Acceptance Criteria\n\n"
PLAN_ONLY = PLAN.replace("spec_export.md", "N/A - plan-only run") + LEGEND
USER = "### User Testable Acceptance Criteria\n\n"
DELIVERY = "### Delivery Testable Acceptance Criteria\n\n"
OPEN_USER = "<details>\n<summary>Criteria copied from the spec</summary>\n\n"
CLOSE_USER = "</details>\n\n"


def plan_groups(groups):
    return "\n".join("#" + line if line.startswith("###") else line for line in groups.split("\n"))


USER_GROUPS = plan_groups(HAPPY + failure("- **F1:** disk full\n", ac(3, "F1")) + corner(EDGE_ITEMS, EDGE_ACS))
DELIVERY_GROUPS = USER_GROUPS.replace("UTAC-", "DTAC-")
EMPTY_GROUPS = "#### Happy Path\n\nNone\n\n#### Failure Scenarios\n\nNone\n\n#### Corner Cases\n\nNone\n\n"
USER_SECTION = USER + OPEN_USER + USER_GROUPS + CLOSE_USER
DELIVERY_SECTION = DELIVERY + DELIVERY_GROUPS


@pytest.mark.parametrize("legend", ["", LEGEND], ids=["no legend", "scoring legend"])
def test_paired_plan_can_reuse_inventory_numbers_for_deliveries(tmp_path, run_checker, legend):
    path = tmp_path / "plan_export.md"
    path.write_text(PLAN + legend + USER_SECTION + DELIVERY_SECTION)
    result = run_checker(path)
    assert (result.returncode, result.stdout) == (0, "")


def test_paired_plan_can_have_no_delivery_criteria(tmp_path, run_checker):
    path = tmp_path / "plan_export.md"
    path.write_text(PLAN + USER_SECTION + DELIVERY + EMPTY_GROUPS)
    result = run_checker(path)
    assert (result.returncode, result.stdout) == (0, "")


@pytest.mark.parametrize("literal", ["`<details>`", "``</details>``", "`<details open>`"])
def test_plan_ignores_details_tags_quoted_in_criterion_titles_and_the_preamble(tmp_path, run_checker, literal):
    path = tmp_path / "plan_export.md"
    body = USER_SECTION + DELIVERY_SECTION
    path.write_text(PLAN + "Examples use " + literal + ".\n\n" + body.replace("stream a CSV", f"show {literal}"))
    result = run_checker(path)
    assert (result.returncode, result.stdout) == (0, "")


def test_plan_rejects_real_details_beside_quoted_tags(tmp_path, run_checker):
    path = tmp_path / "plan_export.md"
    path.write_text(PLAN_ONLY + DELIVERY_SECTION.replace("stream a CSV", "show `</details>` <details>"))
    result = run_checker(path)
    assert result.returncode == 1
    assert "details" in result.stdout


def test_paired_plan_ignores_a_fenced_plan_only_example(tmp_path, run_checker):
    path = tmp_path / "plan_export.md"
    example = "\n\n````markdown\nSpec: N/A\n```html\n</details>\n```\n````\n"
    path.write_text(PLAN.replace("spec_export.md", "spec_export.md" + example) + USER_SECTION + DELIVERY_SECTION)
    result = run_checker(path)
    assert (result.returncode, result.stdout) == (0, "")


@pytest.mark.parametrize("section", [USER_SECTION, DELIVERY_SECTION], ids=["copied", "delivery"])
def test_plan_rejects_wrappers_around_one_group(tmp_path, run_checker, section):
    path = tmp_path / "plan_export.md"
    wrapped = section.replace("#### Happy Path", OPEN_USER + "#### Happy Path")
    wrapped = wrapped.replace("#### Failure Scenarios", CLOSE_USER + "#### Failure Scenarios")
    path.write_text(PLAN + (USER_SECTION + DELIVERY_SECTION).replace(section, wrapped))
    result = run_checker(path)
    assert result.returncode == 1
    assert "details" in result.stdout


@pytest.mark.parametrize(
    ("body", "diagnostic"),
    [
        (PLAN + DELIVERY_SECTION, "User Testable Acceptance Criteria"),
        (PLAN + USER_SECTION, "Delivery Testable Acceptance Criteria"),
        (PLAN + DELIVERY_SECTION + USER_SECTION, "User Testable Acceptance Criteria"),
        (PLAN + USER_SECTION * 2 + DELIVERY_SECTION, "User Testable Acceptance Criteria"),
        (PLAN + USER_SECTION + DELIVERY_SECTION * 2, "Delivery Testable Acceptance Criteria"),
        (PLAN_ONLY + USER_SECTION + DELIVERY_SECTION, "Delivery Testable Acceptance Criteria"),
        (PLAN + USER + OPEN_USER + EMPTY_GROUPS + CLOSE_USER + DELIVERY_SECTION, "None"),
        (PLAN + USER + USER_GROUPS + DELIVERY_SECTION, "details"),
        (PLAN + USER_SECTION.replace("<details>", "<details open>", 1) + DELIVERY_SECTION, "details"),
        (PLAN + USER_SECTION.removesuffix(CLOSE_USER) + DELIVERY_SECTION, "details"),
        (PLAN + USER + OPEN_USER + CLOSE_USER + USER_GROUPS + DELIVERY_SECTION, "details"),
        (PLAN + USER_SECTION.replace("#### Corner Cases", CLOSE_USER + OPEN_USER + "#### Corner Cases") + DELIVERY_SECTION, "details"),
        (PLAN_ONLY + DELIVERY + OPEN_USER + DELIVERY_GROUPS + CLOSE_USER, "details"),
        (PLAN_ONLY + OPEN_USER + DELIVERY_SECTION + CLOSE_USER, "details"),
        (PLAN_ONLY + DELIVERY + LEGEND + DELIVERY_GROUPS, "details"),
        (PLAN_ONLY + DELIVERY + "#### Happy Path\n\n" + OPEN_USER + CLOSE_USER + DELIVERY_GROUPS.split("\n\n", 1)[1], "details"),
        (PLAN + USER_SECTION.replace("UTAC-", "DTAC-", 1) + DELIVERY_SECTION, "UTAC"),
        (PLAN_ONLY + DELIVERY_SECTION.replace("DTAC-", "UTAC-", 1), "DTAC"),
        (PLAN_ONLY + DELIVERY_SECTION.replace("##### DTAC-", "#### DTAC-", 1), "#####"),
        (PLAN + USER_SECTION + DELIVERY_SECTION.replace("**Covers:** E1", "**Covers:** E2"), "E2"),
        (PLAN + USER_SECTION.replace("**E1:**", "**E2:**") + DELIVERY_SECTION, "E1"),
        (PLAN + HAPPY + failure("", "None") + corner("", "None"), "User Testable Acceptance Criteria"),
    ],
    ids=[
        "missing-user", "missing-delivery", "reversed", "duplicate-user", "duplicate-delivery",
        "user-in-plan-only", "no-copied-criteria", "missing-wrapper", "open-wrapper", "unclosed-wrapper",
        "closed-before-groups", "split-wrappers", "collapsed-delivery", "collapsed-delivery-heading",
        "legend-inside-delivery", "details-before-title",
        "delivery-in-user", "user-in-delivery", "wrong-title-level", "undefined-delivery-item",
        "user-cannot-cite-delivery-inventory", "historical-plan",
    ],
)
def test_plan_structure_reports_misplaced_groups_and_criteria(tmp_path, run_checker, body, diagnostic):
    path = tmp_path / "plan_export.md"
    path.write_text(body)
    result = run_checker(path)
    assert result.returncode == 1, result.stderr
    assert diagnostic in result.stdout
