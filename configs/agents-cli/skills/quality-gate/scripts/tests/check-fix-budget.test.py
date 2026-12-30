import importlib
import json
import re
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "check-fix-budget.py"
sys.path.insert(0, str(SCRIPT.parents[3] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli


def check_budget(tmp_path, selection, selected_ids, tier="Low"):
    selection_file = tmp_path / "selection.json"
    ids_file = tmp_path / "selected-ids.txt"
    if selection is not None:
        selection_file.write_text(selection, encoding="utf-8")
    if selected_ids is not None:
        ids_file.write_text(selected_ids, encoding="utf-8")
    return run_python_cli(
        SCRIPT, "--tier", tier, "--selection", selection_file, "--selected-ids", ids_file
    )


def finding(number, patch, kind):
    return {"id": number, "patch": patch, "kind": kind}


def assert_usage(message, tier, used, limit):
    assert tier in message
    assert re.findall(r"\b\d+\b", message) == [str(used), str(limit)]


def assert_invalid(result, detail):
    assert result.returncode == 2
    assert detail in result.stderr.lower()
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("tier, limit", [("Low", 1), ("Medium", 3), ("High", 5), ("Unknown", 0)],
                         ids=["Low", "Medium", "High", "Unknown"])
def test_accepts_exact_optional_limit_with_extra_required_fixes_in_any_order(tmp_path, tier, limit):
    rows = [
        finding(19, "restore totals", "required"),
        finding(32, "repair rounding", "required"),
        finding(4, "sort receipts", "regression"),
        finding(8, "trim labels", "inherited"),
        finding(16, "sort invoices", "regression"),
        finding(27, "align headers", "inherited"),
        finding(30, "format prices", "regression"),
    ][:limit + 2]
    selected_ids = "".join(f"{row['id']}\n" for row in reversed(rows))
    result = check_budget(tmp_path, json.dumps(rows), selected_ids, tier)
    assert result.returncode == 0, result.stderr
    assert_usage(result.stdout, tier, limit, limit)


def test_accepts_empty_selection_and_empty_id_file(tmp_path):
    result = check_budget(tmp_path, "[]", "")
    assert result.returncode == 0, result.stderr
    assert_usage(result.stdout, "Low", 0, 1)


@pytest.mark.parametrize("kind", ["regression", "inherited"])
def test_charges_one_optional_fix_for_two_findings_sharing_a_patch(tmp_path, kind):
    rows = [finding(7, "repair rounding", kind), finding(21, "repair rounding", kind)]
    result = check_budget(tmp_path, json.dumps(rows), "7\n21\n")
    assert result.returncode == 0, result.stderr
    assert_usage(result.stdout, "Low", 1, 1)


@pytest.mark.parametrize("tier, used, limit", [("Low", 2, 1), ("Medium", 4, 3), ("High", 6, 5), ("Unknown", 1, 0)],
                         ids=["Low", "Medium", "High", "Unknown"])
def test_rejects_one_over_the_combined_regression_and_inherited_limit(tmp_path, tier, used, limit):
    rows = [
        finding(1, "sort receipts", "regression"),
        finding(2, "trim labels", "inherited"),
        finding(3, "sort invoices", "regression"),
        finding(4, "align headers", "inherited"),
        finding(5, "format prices", "regression"),
        finding(6, "round totals", "inherited"),
    ][:used]
    selected_ids = "".join(f"{row['id']}\n" for row in rows)
    result = check_budget(tmp_path, json.dumps(rows), selected_ids, tier)
    assert result.returncode == 1
    assert_usage(result.stdout + result.stderr, tier, used, limit)


@pytest.mark.parametrize(
    "selected_ids",
    [
        pytest.param("1\n2\n", id="missing-from-selection"),
        pytest.param("", id="extra-in-selection"),
        pytest.param("1\n1\n", id="duplicate-line"),
        pytest.param("1\nx\n", id="unparseable-line"),
        pytest.param("1\n0\n", id="zero-line"),
        pytest.param("1\n\n", id="blank-line"),
    ],
)
def test_rejects_mismatched_or_invalid_selected_ids(tmp_path, selected_ids):
    result = check_budget(tmp_path, json.dumps([finding(1, "sort receipts", "required")]), selected_ids)
    assert_invalid(result, "id")


def test_rejects_repeated_finding_id_in_selection(tmp_path):
    rows = [finding(1, "sort receipts", "required"), finding(1, "round totals", "required")]
    result = check_budget(tmp_path, json.dumps(rows), "1\n")
    assert_invalid(result, "id")


@pytest.mark.parametrize(
    "first, second",
    [
        pytest.param("required", "regression", id="required-regression"),
        pytest.param("required", "inherited", id="required-inherited"),
        pytest.param("regression", "inherited", id="regression-inherited"),
    ],
)
def test_rejects_conflicting_kinds_for_the_same_patch(tmp_path, first, second):
    rows = [finding(1, "sort receipts", first), finding(2, "sort receipts", second)]
    result = check_budget(tmp_path, json.dumps(rows), "1\n2\n")
    assert_invalid(result, "kind")


@pytest.mark.parametrize(
    "selection, detail",
    [
        pytest.param("[", "json", id="malformed-json"),
        pytest.param("{}", "array", id="non-array"),
        pytest.param("[1]", "object", id="non-object-row"),
        pytest.param('[{"patch":"sort","kind":"required"}]', "id", id="missing-id"),
        pytest.param('[{"id":1,"kind":"required"}]', "patch", id="missing-patch"),
        pytest.param('[{"id":1,"patch":"sort"}]', "kind", id="missing-kind"),
        pytest.param('[{"id":1,"patch":"sort","kind":"required","extra":2}]', "extra", id="unknown-field"),
        pytest.param('[{"id":1,"patch":"sort","patch":"sort","kind":"required"}]', "patch", id="duplicate-key"),
    ],
)
def test_rejects_malformed_selection_and_invalid_fields(tmp_path, selection, detail):
    result = check_budget(tmp_path, selection, "1\n")
    assert_invalid(result, detail)


@pytest.mark.parametrize(
    "field, value",
    [
        pytest.param("id", 0, id="zero-id"),
        pytest.param("id", -1, id="negative-id"),
        pytest.param("id", "1", id="string-id"),
        pytest.param("id", True, id="boolean-id"),
        pytest.param("id", 1.5, id="fractional-id"),
        pytest.param("patch", 1, id="numeric-patch"),
        pytest.param("patch", "", id="empty-patch"),
        pytest.param("patch", "  ", id="blank-patch"),
        pytest.param("patch", " sort", id="leading-space"),
        pytest.param("patch", "sort ", id="trailing-space"),
        pytest.param("kind", "optional", id="unknown-kind"),
        pytest.param("kind", [], id="non-string-kind"),
    ],
)
def test_rejects_invalid_finding_values(tmp_path, field, value):
    row = finding(1, "sort receipts", "required")
    row[field] = value
    result = check_budget(tmp_path, json.dumps([row]), "1\n")
    assert_invalid(result, field)


def test_rejects_unknown_tier(tmp_path):
    result = check_budget(tmp_path, "[]", "", tier="Extreme")
    assert_invalid(result, "tier")


@pytest.mark.parametrize(
    "selection, selected_ids, detail",
    [
        pytest.param(None, "", "selection", id="missing-selection"),
        pytest.param("[]", None, "selected-ids", id="missing-selected-ids"),
    ],
)
def test_rejects_unreadable_input_file(tmp_path, selection, selected_ids, detail):
    result = check_budget(tmp_path, selection, selected_ids)
    assert_invalid(result, detail)


def test_help_lists_required_options():
    result = run_python_cli(SCRIPT, "--help")
    assert result.returncode == 0
    assert "--tier" in result.stdout
    assert "--selection" in result.stdout
    assert "--selected-ids" in result.stdout
