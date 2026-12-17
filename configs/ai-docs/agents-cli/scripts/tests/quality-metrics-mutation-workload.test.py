import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quality_metrics.deadline import DeadlineResult
from quality_metrics.mutation_budget import BaselineDeadlineExceeded
from quality_metrics.mutation_workload import NativeFile, collect_readback, native_estimator
from quality_metrics.tools import ToolError

PATH = "shop/checkout.py"
FUNCTION = "shop.checkout.x_total"
FIRST = f"{FUNCTION}__mutmut_1"
SECOND = f"{FUNCTION}__mutmut_2"
THIRD = f"{FUNCTION}__mutmut_3"
DEADLINE = 50
DECIDED = ("killed", "survived", "no tests")


def forecast_row(mutant, seconds, line=2):
    return {
        "mutant": mutant, "test_seconds": seconds, "path": PATH,
        "diff": f"--- {PATH}\n+++ {PATH}\n@@ -{line} +{line} @@\n-return subtotal\n+return total",
    }


@pytest.fixture
def forecast(tmp_path):
    target = NativeFile(PATH, [(21, 21)], {"x_total": (20, 25)}, [f"{FUNCTION}__mutmut_*"])

    def estimate(result, *, errors=None, clock=10):
        calls = []

        def run(command, deadline, cwd, env):
            calls.append((command, deadline, cwd, env))
            return result

        tools = SimpleNamespace(run=run, clock=lambda: clock)
        estimator, locations = native_estimator(tmp_path, {PATH: target}, errors or {}, DEADLINE, tools)
        return estimator, locations, calls

    return estimate


def forecast_result(rows):
    return DeadlineResult(killed=False, returncode=0, stdout=json.dumps(rows))


def test_forecast_counts_changed_variants_and_assigns_zero_time_to_untested_ones(forecast, tmp_path):
    estimator, locations, calls = forecast(forecast_result([
        forecast_row(FIRST, 7.5), forecast_row(SECOND, None), forecast_row(THIRD, 90, line=4),
    ]))

    estimate = estimator(tmp_path, PATH, [(21, 21)], DEADLINE)

    assert (estimate.test_seconds, estimate.mutants) == (3.75, 2)
    assert locations == {PATH: {FIRST: (21, "return total"), SECOND: (21, "return total"), THIRD: None}}
    [(command, deadline, cwd, env)] = calls
    assert json.loads(command[-1]) == [f"{FUNCTION}__mutmut_*"]
    assert (deadline, cwd, env) == (DEADLINE, tmp_path, None)


def test_forecast_returns_zero_cost_if_every_variant_is_outside_the_changed_range(forecast, tmp_path):
    estimator, locations, _ = forecast(forecast_result([forecast_row(FIRST, 7.5, line=4)]))

    estimate = estimator(tmp_path, PATH, [(21, 21)], DEADLINE)

    assert (estimate.test_seconds, estimate.mutants) == (0.0, 0)
    assert locations == {PATH: {FIRST: None}}


@pytest.mark.parametrize("rows, diagnostic", [
    pytest.param({}, "expected an array", id="object-instead-of-list"),
    pytest.param([{}], "requires a mutant ID and assigned test time", id="missing-fields"),
    pytest.param([forecast_row(FIRST, -1)], "invalid assigned test time", id="negative-time"),
    pytest.param([forecast_row(FIRST, True)], "invalid assigned test time", id="boolean-time"),
    pytest.param([forecast_row(FIRST, float("inf"))], "invalid assigned test time", id="infinite-time"),
    pytest.param([forecast_row(f"{FUNCTION}__mutmut_x", 1)], "unexpected Mutmut variant", id="bad-variant-id"),
    pytest.param([forecast_row(FIRST, 1), forecast_row(FIRST, 2)], "duplicate Mutmut variant", id="duplicate-id"),
    pytest.param([{**forecast_row(FIRST, 1), "path": "other.py"}], "requires a source path and diff", id="wrong-path"),
    pytest.param([], "no matching variants", id="no-matching-variants"),
])
def test_forecast_refuses_invalid_native_measurement_rows(forecast, tmp_path, rows, diagnostic):
    estimator, _, _ = forecast(forecast_result(rows))

    with pytest.raises(ToolError, match=diagnostic):
        estimator(tmp_path, PATH, [(21, 21)], DEADLINE)


@pytest.mark.parametrize("result, clock, diagnostic", [
    pytest.param(DeadlineResult(killed=False, returncode=0), DEADLINE, "before the Mutmut forecast", id="expired-before"),
    pytest.param(DeadlineResult(killed=True), 10, "while collecting the Mutmut forecast", id="expired-during"),
])
def test_deadline_exhaustion_refuses_to_estimate_a_file(forecast, tmp_path, result, clock, diagnostic):
    estimator, locations, calls = forecast(result, clock=clock)

    with pytest.raises(BaselineDeadlineExceeded, match=diagnostic):
        estimator(tmp_path, PATH, [(21, 21)], DEADLINE)
    assert locations == {}
    assert len(calls) == (clock < DEADLINE)


def test_forecast_propagates_a_known_file_error(forecast, tmp_path):
    original = ToolError("invalid source")
    estimator, _, _ = forecast(forecast_result([]), errors={PATH: original})

    with pytest.raises(ToolError) as error:
        estimator(tmp_path, PATH, [(21, 21)], DEADLINE)
    assert error.value is original


def readback_result(rows, *, killed=False, suffix=""):
    return DeadlineResult(killed=killed, returncode=None if killed else 0,
                          stdout="".join(json.dumps(row) + "\n" for row in rows) + suffix)


def test_readback_keeps_decided_variants_and_marks_pending_functions_incomplete():
    result = readback_result([
        ["x_total", "killed", None, FIRST], ["x_total", "not checked", None, SECOND],
        ["x_total", None, None],
    ])

    readback = collect_readback(result, PATH, False, [FIRST, SECOND], DECIDED)

    assert readback.native_statuses == {FIRST: "killed"}
    assert readback.completed == {"x_total"}
    assert readback.incomplete_functions == {"x_total"}
    assert not readback.killed


@pytest.mark.parametrize("row", [
    pytest.param(["x_total", "killed", None, THIRD], id="unexpected-id"),
    pytest.param(["x_total", "survived", None, FIRST], id="duplicate-id"),
    pytest.param(["x_tax", "killed", None, SECOND], id="wrong-function"),
    pytest.param(["x_total", "killed", None], id="missing-id"),
])
def test_readback_rejects_conflicting_rows_without_discarding_known_results(row):
    result = readback_result([["x_total", "killed", None, FIRST], row])

    readback = collect_readback(result, PATH, False, [FIRST, SECOND], DECIDED)

    assert readback.native_statuses == {FIRST: "killed"}
    assert readback.incomplete_functions == {"x_total", row[0]}


def test_readback_keeps_complete_rows_when_deadline_truncates_the_last_row():
    result = readback_result([["x_total", "survived", None, FIRST]], killed=True, suffix='["x_total"')

    readback = collect_readback(result, PATH, True, [FIRST, SECOND], DECIDED)

    assert readback.killed
    assert readback.native_statuses == {FIRST: "survived"}
    assert readback.incomplete_functions == {"x_total"}


def test_readback_keeps_legacy_diff_when_native_ids_are_unavailable():
    diff = "@@ -2 +2 @@\n-return subtotal\n+return total"
    result = readback_result([["x_total", "survived", diff], ["x_total", None, None]])

    readback = collect_readback(result, PATH, False, None, DECIDED)

    assert readback.mutants == [("x_total", "survived", diff)]
    assert readback.completed == {"x_total"}
    assert readback.native_statuses == {}


def test_readback_refuses_invalid_complete_output():
    result = readback_result([], suffix="broken\n")

    with pytest.raises(ToolError, match=f"invalid mutmut readback for {PATH}"):
        collect_readback(result, PATH, False, [FIRST], DECIDED)


def test_readback_refuses_a_failed_reader_when_mutation_finished():
    result = DeadlineResult(killed=False, returncode=1, stderr="cannot read results")

    with pytest.raises(ToolError, match="mutmut readback failed: cannot read results"):
        collect_readback(result, PATH, False, [FIRST], DECIDED)
