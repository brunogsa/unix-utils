import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quality_metrics.deadline import DeadlineResult
from quality_metrics.mutation_budget import BaselineDeadlineExceeded
from quality_metrics.mutation_workload import (
    FORECAST_LAUNCHER, MUTMUT_COMMAND, MUTMUT_FORECAST, NativeFile, collect_readback,
    combined_readback, native_estimator, read_saved_mutants,
)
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
    def estimate(result, *, errors=None, clock=10, function=FUNCTION):
        target = NativeFile(PATH, [(21, 21)], {function.rsplit(".", 1)[-1]: (20, 25)}, [f"{function}__mutmut_*"])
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
    assert estimate.mutant_source == "generated Mutmut variants on changed lines"
    assert estimate.test_time_source == "mean measured test seconds assigned by Mutmut per generated variant"
    assert locations == {PATH: {FIRST: (21, "return total"), SECOND: (21, "return total"), THIRD: None}}
    [(command, deadline, cwd, env)] = calls
    assert command[:-1] == [*MUTMUT_COMMAND[:-1], "python", "-c", FORECAST_LAUNCHER, str(MUTMUT_FORECAST)]
    assert json.loads(command[-1]) == [f"{FUNCTION}__mutmut_*"]
    assert (deadline, cwd, env) == (DEADLINE, tmp_path, None)


def test_forecast_returns_zero_cost_if_every_variant_is_outside_the_changed_range(forecast, tmp_path):
    estimator, locations, _ = forecast(forecast_result([forecast_row(FIRST, 7.5, line=4)]))

    estimate = estimator(tmp_path, PATH, [(21, 21)], DEADLINE)

    assert (estimate.test_seconds, estimate.mutants) == (0.0, 0)
    assert locations == {PATH: {FIRST: None}}


@pytest.mark.parametrize("seconds", [0, 0.5], ids=["zero", "fractional"])
def test_forecast_accepts_short_assigned_test_times(forecast, tmp_path, seconds):
    estimator, _, _ = forecast(forecast_result([forecast_row(FIRST, seconds)]))

    estimate = estimator(tmp_path, PATH, [(21, 21)], DEADLINE)

    assert (estimate.test_seconds, estimate.mutants) == (seconds, 1)


def test_forecast_uses_the_last_variant_separator_in_a_function_name(forecast, tmp_path):
    function = f"{FUNCTION}__mutmut_legacy"
    mutant = f"{function}__mutmut_1"
    estimator, locations, _ = forecast(forecast_result([forecast_row(mutant, 1)]), function=function)

    assert estimator(tmp_path, PATH, [(21, 21)], DEADLINE).mutants == 1
    assert locations == {PATH: {mutant: (21, "return total")}}


@pytest.mark.parametrize("rows, diagnostic", [
    pytest.param({}, "invalid Mutmut forecast: expected an array of variants", id="object-instead-of-list"),
    pytest.param([{}], "invalid Mutmut forecast: each variant requires a mutant ID and assigned test time", id="missing-fields"),
    pytest.param([None], "invalid Mutmut forecast: each variant requires a mutant ID and assigned test time", id="non-dict-row"),
    pytest.param([forecast_row(None, 1)], "invalid Mutmut forecast: each variant requires a mutant ID and assigned test time", id="missing-id"),
    pytest.param([{"mutant": FIRST}], "invalid Mutmut forecast: each variant requires a mutant ID and assigned test time", id="missing-time"),
    pytest.param([forecast_row(FIRST, -1)], f"invalid Mutmut forecast: invalid assigned test time for {FIRST}", id="negative-time"),
    pytest.param([forecast_row(FIRST, True)], f"invalid Mutmut forecast: invalid assigned test time for {FIRST}", id="boolean-time"),
    pytest.param([forecast_row(FIRST, float("inf"))], f"invalid Mutmut forecast: invalid assigned test time for {FIRST}", id="infinite-time"),
    pytest.param([forecast_row(f"{FUNCTION}__mutmut_x", 1)], f"invalid Mutmut forecast: unexpected Mutmut variant {FUNCTION}__mutmut_x", id="bad-variant-id"),
    pytest.param([forecast_row("shop.checkout.x_tax__mutmut_1", 1)], "invalid Mutmut forecast: unexpected Mutmut variant shop.checkout.x_tax__mutmut_1", id="unknown-function"),
    pytest.param([forecast_row(FIRST, 1), forecast_row(FIRST, 2)], f"invalid Mutmut forecast: duplicate Mutmut variant {FIRST}", id="duplicate-id"),
    pytest.param([{**forecast_row(FIRST, 1), "path": "other.py"}], f"invalid Mutmut forecast: variant requires a source path and diff for {PATH}", id="wrong-path"),
    pytest.param([], f"Mutmut forecast returned no matching variants for {PATH}", id="no-matching-variants"),
])
def test_forecast_refuses_invalid_native_measurement_rows(forecast, tmp_path, rows, diagnostic):
    estimator, _, _ = forecast(forecast_result(rows))

    with pytest.raises(ToolError) as error:
        estimator(tmp_path, PATH, [(21, 21)], DEADLINE)
    assert str(error.value) == diagnostic


@pytest.mark.parametrize("result, clock, diagnostic", [
    pytest.param(DeadlineResult(killed=False, returncode=0), DEADLINE, "mutation deadline reached before the Mutmut forecast", id="expired-before"),
    pytest.param(DeadlineResult(killed=True), 10, "mutation deadline reached while collecting the Mutmut forecast", id="expired-during"),
])
def test_deadline_exhaustion_refuses_to_estimate_a_file(forecast, tmp_path, result, clock, diagnostic):
    estimator, locations, calls = forecast(result, clock=clock)

    with pytest.raises(BaselineDeadlineExceeded) as error:
        estimator(tmp_path, PATH, [(21, 21)], DEADLINE)
    assert str(error.value) == diagnostic
    assert locations == {}
    assert len(calls) == (clock < DEADLINE)


def test_forecast_propagates_a_known_file_error(forecast, tmp_path):
    original = ToolError("invalid source")
    estimator, _, _ = forecast(forecast_result([]), errors={PATH: original})

    with pytest.raises(ToolError) as error:
        estimator(tmp_path, PATH, [(21, 21)], DEADLINE)
    assert error.value is original


@pytest.mark.parametrize("stdout, stderr, diagnostic", [
    pytest.param("secondary", "  primary  ", "primary", id="stderr-preferred"),
    pytest.param("  details  ", "", "details", id="stdout-fallback"),
    pytest.param("", "", "Mutmut forecast failed without output", id="empty-output"),
])
def test_forecast_preserves_process_failure_diagnostics(forecast, tmp_path, stdout, stderr, diagnostic):
    estimator, _, _ = forecast(DeadlineResult(killed=False, returncode=1, stdout=stdout, stderr=stderr))

    with pytest.raises(ToolError) as error:
        estimator(tmp_path, PATH, [(21, 21)], DEADLINE)
    assert str(error.value) == diagnostic


def test_forecast_rejects_overflowing_total_assigned_time(forecast, tmp_path):
    estimator, _, _ = forecast(forecast_result([forecast_row(FIRST, 1e308), forecast_row(SECOND, 1e308)]))

    with pytest.raises(ToolError) as error:
        estimator(tmp_path, PATH, [(21, 21)], DEADLINE)
    assert str(error.value) == f"assigned Mutmut test time overflow for {PATH}"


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


def test_readback_keeps_complete_rows_when_reader_fails_after_mutation_is_killed():
    stdout = json.dumps(["x_total", "survived", None, FIRST]) + "\ntruncated"
    result = DeadlineResult(killed=False, returncode=1, stdout=stdout)

    readback = collect_readback(result, PATH, True, [FIRST, SECOND], DECIDED)

    assert readback.killed
    assert readback.native_statuses == {FIRST: "survived"}
    assert readback.incomplete_functions == {"x_total"}


def test_readback_rejects_a_duplicate_id_even_if_the_first_result_was_undecided():
    result = readback_result([["x_total", "not checked", None, FIRST], ["x_total", "killed", None, FIRST]])

    readback = collect_readback(result, PATH, False, [FIRST], DECIDED)

    assert readback.native_statuses == {}
    assert readback.incomplete_functions == {"x_total"}


def test_readback_preserves_the_variant_separator_inside_a_function_name():
    mutant = f"{FUNCTION}__mutmut_legacy__mutmut_1"
    result = readback_result([["x_total__mutmut_legacy", "killed", None, mutant]])

    readback = collect_readback(result, PATH, False, [mutant], DECIDED)

    assert readback.native_statuses == {mutant: "killed"}
    assert readback.incomplete_functions == set()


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


@pytest.fixture
def readback_target():
    return SimpleNamespace(
        path=PATH, functions={"x_total": (2, 3)}, locations={FIRST: (2, "return total")},
        selectors=lambda: [FIRST],
    )


def test_killed_combined_run_recovers_from_invalid_output_in_the_mutation_tree(tmp_path, readback_target):
    calls = []

    def read(command, deadline, cwd, env):
        calls.append((cwd, deadline))
        return readback_result([["x_total", "killed", None, FIRST]])

    result = combined_readback(tmp_path, readback_target, DEADLINE, read,
                               readback_result([], killed=True, suffix="bad\n"))

    assert calls == [(tmp_path, DEADLINE)]
    assert result.native_statuses == {FIRST: "killed"}


def test_killed_combined_run_retains_decisions_when_recovery_cannot_read_saved_results(tmp_path, readback_target):
    def read(*args):
        raise ToolError("saved mutation results were unreadable")

    result = combined_readback(tmp_path, readback_target, DEADLINE, read,
                               readback_result([["x_total", "killed", None, FIRST]], killed=True))

    assert result.native_statuses == {FIRST: "killed"}


def test_killed_combined_run_recovers_the_most_complete_legacy_decisions(tmp_path):
    target = SimpleNamespace(path=PATH, functions={"x_total": (2, 3)}, locations=None)
    first_row = ["x_total", "killed", None]
    second_row = ["x_total", "survived", "@@ -2 +2 @@\n-return subtotal\n+return total"]
    original = readback_result([first_row], killed=True)
    recovered = readback_result([first_row, second_row])

    result = combined_readback(tmp_path, target, DEADLINE, lambda *args: recovered, original)

    assert result.mutants == [tuple(first_row), tuple(second_row)]


def test_invalid_saved_output_after_a_killed_run_marks_native_function_unfinished(tmp_path, readback_target):
    result = read_saved_mutants(tmp_path, readback_target, DEADLINE,
                               lambda *args: readback_result([], suffix="bad\n"), True)

    assert result.native_statuses == {}
    assert result.incomplete_functions == {"x_total"}
    assert result.killed
