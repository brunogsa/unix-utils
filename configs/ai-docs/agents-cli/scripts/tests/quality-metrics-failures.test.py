import importlib
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import cast

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    JEST_CRASH_STUB,
    SCRIPTS_DIR,
    NothingDeferredToolMap,
    commit_all,
    coverage_records_of,
    generous_policy,
    head_of,
    install_global_collector,
    install_stub_tool,
    make_repo,
    path_without_tool,
)

sys.path.insert(0, str(SCRIPTS_DIR))

import pytest

import quality_metrics.failures as failures_module
from quality_metrics.failures import (
    HEADROOM_MAX_WAIT_SECONDS,
    TOOL_TIMEOUT_SECONDS,
    TimeoutPolicy,
    ToolTimedOutTwice,
    ask_unless_deferred,
    function_tool_failure_records,
    holds_commit,
    machine_has_headroom,
    measure_language_entry_or_ask,
    wait_for_headroom_script,
)
from quality_metrics.functions import FunctionToolError
from quality_metrics.duplication import CODE_METRIC, TEST_METRIC
from quality_metrics.crap import CRAP_LIMIT
from quality_metrics.deferred import deferred_crap_measurements, deferred_measurement
from quality_metrics.declaration import load_declaration
from quality_metrics.functions import FunctionMeasure, is_over_limit, measurement
from quality_metrics.size import FUNCTION_LINES_LIMIT, TEST_FUNCTION_LINES_LIMIT
from quality_metrics.collection import CoverageRun
from quality_metrics.tool_map import DETECTOR_RULES_PATH, LazyToolMap, load_detector_rules, record_deferred_tool
from quality_metrics.tools import ToolError, run_command
from quality_metrics.touched import Target, touched_files_since

write_shell_stub = importlib.import_module("shell_stub").write_shell_stub

MEASURED_COMPLEXITY = {"metric": "complexity", "value": 7}

SESSION_ID = "session-4c9e21"


def timing_out_then(outcomes, timeouts_seen):
    """A tool attempt: raises a timeout for each None, else
    returns the outcome."""
    remaining = list(outcomes)

    def attempt(timeout_seconds):
        timeouts_seen.append(timeout_seconds)
        outcome = remaining.pop(0)
        if outcome is None:
            raise subprocess.TimeoutExpired(["lizard"], timeout_seconds)
        return outcome

    return attempt


def waiter_recording(budgets, went_go=True, seconds_waited=5):
    """A `wait_for_headroom` stand-in: records each budget it is
    handed and answers `(went_go, seconds_waited)`."""

    def wait(budget):
        budgets.append(budget)
        return went_go, seconds_waited

    return wait


def stub_headroom_script(tmp_path, monkeypatch, body):
    """Point the headroom wait at a sh script running `body`."""
    script = tmp_path / "stub-headroom.sh"
    write_shell_stub(script, f"#!/bin/sh\n{body}\n")
    monkeypatch.setattr(failures_module, "HEADROOM_SCRIPT", script)


def repo_with_crashing_jest(tmp_path, monkeypatch):
    """A repo whose jest dies on an internal error, and its one
    JS target."""
    repo = make_repo(tmp_path, {"jest.config.js": "module.exports = {};\n", "src/cart.js": "// covered\n"})
    install_stub_tool(tmp_path, monkeypatch, "jest", JEST_CRASH_STUB)
    return repo, Target(repo / "src/cart.js", "js", None, repo_path="src/cart.js")


def lazy_tool_map_with_detectors(repo, map_dir):
    """The repo's tool map under the real detector rules, so a
    jest config lists jest."""
    return LazyToolMap(repo, head_of(repo), load_detector_rules(DETECTOR_RULES_PATH), SESSION_ID, map_dir)


def test_should_report_the_measured_value_with_no_ask_when_the_retry_after_a_120_second_timeout_succeeds():
    timeouts_seen = []
    policy = TimeoutPolicy(headroom_is_go=lambda: True, wait_for_headroom=waiter_recording([]))

    result = policy.run(timing_out_then([None, MEASURED_COMPLEXITY], timeouts_seen))

    assert result == MEASURED_COMPLEXITY
    assert timeouts_seen == [TOOL_TIMEOUT_SECONDS, TOOL_TIMEOUT_SECONDS]
    assert TOOL_TIMEOUT_SECONDS == 120


def test_should_wait_for_headroom_and_retry_instead_of_asking_when_headroom_is_no_go():
    budgets = []
    timeouts_seen = []
    policy = TimeoutPolicy(headroom_is_go=lambda: False, wait_for_headroom=waiter_recording(budgets))

    result = policy.run(timing_out_then([None, MEASURED_COMPLEXITY], timeouts_seen))

    assert result == MEASURED_COMPLEXITY
    assert len(budgets) == 1
    assert len(timeouts_seen) == 2


def test_should_hand_the_waiter_the_wait_budget_left_after_the_time_already_waited():
    budgets = []
    timeouts_seen = []
    policy = TimeoutPolicy(
        headroom_is_go=lambda: False, wait_for_headroom=waiter_recording(budgets, seconds_waited=200)
    )

    policy.run(timing_out_then([None, None, MEASURED_COMPLEXITY], timeouts_seen))

    assert budgets == [HEADROOM_MAX_WAIT_SECONDS, HEADROOM_MAX_WAIT_SECONDS - 200]


@pytest.mark.parametrize(
    ("thresholds", "expected_go"),
    [
        ({"HEADROOM_MIN_FREE_DISK_MB": "0", "HEADROOM_MIN_FREE_MEM_MB": "0", "HEADROOM_MIN_FREE_CPU_PCT": "0"}, True),
        ({"HEADROOM_MIN_FREE_DISK_MB": "999999999999"}, False),
    ],
    ids=["go", "no-go"],
)
def test_should_read_the_headroom_verdict_from_check_machine_headroom(monkeypatch, thresholds, expected_go):
    for name, value in thresholds.items():
        monkeypatch.setenv(name, value)

    assert machine_has_headroom() is expected_go


def test_should_mark_a_deferred_result_non_blocking_so_no_commit_is_held():
    target = Target(Path("src/cart.py"), "python", {4})
    deferred_function = FunctionMeasure("apply_discount", 3, 9, 12, 5, 2, 2)
    oversized_function = FunctionMeasure("price_order", 12, 90, 80, 5, 2, 2)
    deferred = deferred_measurement(target, "crap", 8, deferred_function)
    oversized = measurement(target, "size", oversized_function.nloc, FUNCTION_LINES_LIMIT, oversized_function)

    assert deferred["label"] == "pessimistic, tooling deferred"
    assert deferred["pessimistic"] is True
    assert is_over_limit(oversized)
    assert holds_commit([deferred]) is False
    assert holds_commit([deferred, oversized]) is True


FUNCTION_TOOL_METRICS = [
    "size", "nesting", "parameters", "cognitive_complexity", "crap",
    CODE_METRIC, TEST_METRIC,
]


def nothing_deferred_coverage_run(repo_dir):
    """A run with a tool map whose batch deferred no tool."""

    # The fake duck-types the one member these paths read:
    # entry()["deferred"].
    fake = cast(LazyToolMap, NothingDeferredToolMap())
    return CoverageRun(repo_dir, tool_map=fake)


@pytest.mark.parametrize("metric", FUNCTION_TOOL_METRICS)
def test_should_flag_a_function_metric_over_its_limit_when_its_function_tool_failed(
    tmp_path, metric
):
    target = Target(Path("src/cart.py"), "python", {4})
    error = FunctionToolError("lizard", "lizard crashed with a traceback")

    (record,) = function_tool_failure_records(
        target, [metric], error, nothing_deferred_coverage_run(tmp_path)
    )

    assert record["metric"] == metric
    assert is_over_limit(record)
    assert record["pessimistic"] is True
    assert record["label"] == "pessimistic, tooling deferred"


def test_should_score_coverage_0_percent_when_its_function_tool_failed(tmp_path):
    target = Target(Path("src/cart.py"), "python", {4})
    error = FunctionToolError("lizard", "lizard crashed with a traceback")

    (record,) = function_tool_failure_records(
        target, ["coverage"], error, nothing_deferred_coverage_run(tmp_path)
    )

    assert (record["metric"], record["value"], record["pessimistic"]) == ("coverage", 0, True)


def test_should_list_every_touched_function_as_a_pessimistic_crap_violation_when_complexity_is_deferred():
    target = Target(Path("src/rows.js"), "javascript", {3, 14})
    parse_row = FunctionMeasure("parseRow", 1, 10, 9, 4, 2, 2)
    format_row = FunctionMeasure("formatRow", 12, 20, 8, 3, 1, 1)

    records = deferred_crap_measurements(target, [parse_row, format_row])

    assert [(record["function"], record["metric"]) for record in records] == [
        ("parseRow", "crap"),
        ("formatRow", "crap"),
    ]
    assert all(is_over_limit(record) for record in records)
    assert all(record["value"] > CRAP_LIMIT for record in records)
    assert {record["label"] for record in records} == {"pessimistic, tooling deferred"}
    assert all(record["pessimistic"] is True for record in records)
    assert holds_commit(records) is False


def python_only_declaration(tmp_path):
    """A declaration whose only language entry is Python."""
    declaration_path = tmp_path / "quality-metrics.yaml"
    declaration_path.write_text(
        "excluded_paths: []\n"
        "ignored_extensions: [.md]\n"
        "per_unit: []\n"
        "languages:\n"
        "  python:\n"
        "    extensions: [.py]\n"
        "    metrics: [crap, size]\n"
    )
    return load_declaration(declaration_path)


def test_should_list_a_file_with_no_language_entry_as_not_measured_and_scored_pessimistically_after_an_ask(
    tmp_path,
):
    repo = make_repo(tmp_path, {"lib/convert.rb": "def convert(value)\n  value.to_s\nend\n"})
    base_sha = head_of(repo)
    tool_map = LazyToolMap(repo, base_sha, [], SESSION_ID, tmp_path)
    declaration = python_only_declaration(tmp_path)

    before_defer = measure_language_entry_or_ask(
        declaration, "lib/convert.rb", tool_map
    )
    record_deferred_tool(repo, base_sha, "language entry (.rb)", SESSION_ID, tmp_path)
    after_defer = measure_language_entry_or_ask(
        declaration, "lib/convert.rb", tool_map
    )

    assert before_defer["ask"]["tool"] == "language entry (.rb)"
    assert before_defer["ask"]["choices"] == ["fix now", "defer"]
    assert "no language entry claims 'lib/convert.rb'" in before_defer["ask"]["reason"]
    assert before_defer["measurements"] == []
    assert after_defer["ask"] is None
    assert len(after_defer["measurements"]) == 1
    unmeasured = after_defer["measurements"][0]
    assert unmeasured["file"] == "lib/convert.rb"
    assert unmeasured["status"] == "not measured: no language entry"
    assert unmeasured["label"] == "pessimistic, tooling deferred"
    assert unmeasured["pessimistic"] is True
    assert unmeasured["value"] is None
    assert holds_commit(after_defer["measurements"]) is False


def test_should_stop_waiting_and_ask_when_the_waiter_reports_headroom_never_went_go():
    budgets = []
    timeouts_seen = []
    policy = TimeoutPolicy(
        headroom_is_go=lambda: False, wait_for_headroom=waiter_recording(budgets, went_go=False, seconds_waited=0)
    )

    with pytest.raises(ToolTimedOutTwice):
        policy.run(timing_out_then([None, MEASURED_COMPLEXITY], timeouts_seen))

    assert len(budgets) == 1
    assert len(timeouts_seen) == 1


def test_should_stop_waiting_without_calling_the_waiter_once_the_wait_cap_is_spent():
    budgets = []
    timeouts_seen = []
    policy = TimeoutPolicy(
        headroom_is_go=lambda: False,
        wait_for_headroom=waiter_recording(budgets, seconds_waited=HEADROOM_MAX_WAIT_SECONDS),
    )

    with pytest.raises(ToolTimedOutTwice):
        policy.run(timing_out_then([None, None, MEASURED_COMPLEXITY], timeouts_seen))

    assert len(budgets) == 1
    assert len(timeouts_seen) == 2


def test_should_read_a_headroom_wait_script_run_on_a_machine_with_room_as_went_go(monkeypatch):
    for name in ("HEADROOM_MIN_FREE_DISK_MB", "HEADROOM_MIN_FREE_MEM_MB", "HEADROOM_MIN_FREE_CPU_PCT"):
        monkeypatch.setenv(name, "0")

    went_go, _ = wait_for_headroom_script(0)

    assert went_go is True


def test_should_read_a_failed_headroom_wait_script_run_as_never_went_go_within_seconds(monkeypatch):
    monkeypatch.setenv("HEADROOM_MIN_FREE_DISK_MB", "999999999999")

    went_go, seconds_waited = wait_for_headroom_script(0)

    assert went_go is False
    assert seconds_waited < 30


def test_should_read_a_headroom_wait_script_that_cannot_start_as_never_went_go(tmp_path, monkeypatch):
    monkeypatch.setattr(failures_module, "HEADROOM_SCRIPT", tmp_path / "missing.py")

    went_go, _ = wait_for_headroom_script(0)

    assert went_go is False


def test_should_read_a_headroom_wait_script_killed_past_its_budget_as_never_went_go(tmp_path, monkeypatch):
    stub_headroom_script(tmp_path, monkeypatch, "exec sleep 10")
    monkeypatch.setattr(failures_module, "HEADROOM_WAIT_SLACK_SECONDS", 1)

    went_go, seconds_waited = wait_for_headroom_script(0)

    assert went_go is False
    assert seconds_waited < 8


def test_should_emit_no_second_ask_for_a_tool_already_deferred_in_this_batch(tmp_path):
    repo = make_repo(tmp_path, {"calc.py": "def add(first, second):\n    return first + second\n"})
    base_sha = head_of(repo)
    tool_map = LazyToolMap(repo, base_sha, [], SESSION_ID, tmp_path)

    first_ask = ask_unless_deferred(tool_map, "coverage.py", "coverage", "crashed")
    record_deferred_tool(repo, base_sha, "coverage.py", SESSION_ID, tmp_path)
    second_ask = ask_unless_deferred(tool_map, "coverage.py", "coverage", "crashed")
    other_tool_ask = ask_unless_deferred(tool_map, "jscpd", "code_duplication", "is not installed")

    assert first_ask == {
        "kind": "ask",
        "tool": "coverage.py",
        "metric": "coverage",
        "reason": "crashed",
        "choices": ["fix now", "defer"],
    }
    assert second_ask is None
    assert other_tool_ask is not None
    assert other_tool_ask["tool"] == "jscpd"


def test_should_give_up_and_run_no_third_attempt_when_both_attempts_time_out():
    timeouts_seen = []
    policy = TimeoutPolicy(headroom_is_go=lambda: True, wait_for_headroom=waiter_recording([]))

    with pytest.raises(ToolTimedOutTwice):
        policy.run(timing_out_then([None, None, MEASURED_COMPLEXITY], timeouts_seen))

    assert timeouts_seen == [TOOL_TIMEOUT_SECONDS, TOOL_TIMEOUT_SECONDS]


def test_should_emit_an_ask_for_a_missing_or_crashing_global_tool_and_score_coverage_0_percent_labelled_pessimistic_on_defer(
    tmp_path, monkeypatch
):
    repo, target = repo_with_crashing_jest(tmp_path, monkeypatch)
    base_sha = head_of(repo)
    global_calls = []
    install_global_collector(
        monkeypatch, global_calls, error=ToolError("c8 crashed with a traceback")
    )
    first_run = CoverageRun(repo, lazy_tool_map_with_detectors(repo, tmp_path), policy=generous_policy())

    first_records = coverage_records_of(tmp_path, target, first_run)
    record_deferred_tool(repo, base_sha, "c8", SESSION_ID, tmp_path)
    later_run = CoverageRun(repo, lazy_tool_map_with_detectors(repo, tmp_path), policy=generous_policy())
    later_records = coverage_records_of(tmp_path, target, later_run)

    assert first_run.asks[0]["tool"] == "c8"
    assert first_run.asks[0]["metric"] == "coverage"
    assert "c8 crashed" in first_run.asks[0]["reason"]
    assert later_run.asks == []
    for records in (first_records, later_records):
        assert [(record["value"], record["pessimistic"], record["label"]) for record in records] == [
            (0, True, "pessimistic, tooling deferred")
        ]
    assert len(global_calls) == 1


def test_should_emit_an_ask_when_a_passing_global_coverage_run_writes_no_data(tmp_path, monkeypatch):
    repo = make_repo(tmp_path, {
        "jest.config.js": "module.exports = {};\n",
        "package.json": '{"scripts": {"test": "node --test"}}\n',
        "src/cart.js": "// covered\n",
    })
    target = Target(repo / "src/cart.js", "js", None, repo_path="src/cart.js")
    install_stub_tool(tmp_path, monkeypatch, "jest", JEST_CRASH_STUB)
    install_stub_tool(tmp_path, monkeypatch, "c8", "#!/bin/sh\nexit 0\n")
    coverage_run = CoverageRun(repo, lazy_tool_map_with_detectors(repo, tmp_path), policy=generous_policy())

    records = coverage_records_of(tmp_path, target, coverage_run)

    assert coverage_run.asks[0]["tool"] == "c8"
    assert coverage_run.asks[0]["metric"] == "coverage"
    assert coverage_run.asks[0]["choices"] == ["fix now", "defer"]
    assert "wrote no coverage data" in coverage_run.asks[0]["reason"]
    assert [(record["value"], record["pessimistic"]) for record in records] == [(0, True)]


def test_should_ask_about_the_global_tool_when_the_repo_jest_is_not_installed_and_the_global_tool_crashes(
    tmp_path, monkeypatch
):
    repo = make_repo(tmp_path, {"jest.config.js": "module.exports = {};\n", "src/cart.js": "// covered\n"})
    target = Target(repo / "src/cart.js", "js", None, repo_path="src/cart.js")
    monkeypatch.setenv("PATH", path_without_tool("jest"))
    install_global_collector(
        monkeypatch, [], error=ToolError("c8 crashed with a traceback")
    )
    coverage_run = CoverageRun(repo, lazy_tool_map_with_detectors(repo, tmp_path), policy=generous_policy())

    coverage_records_of(tmp_path, target, coverage_run)

    assert coverage_run.asks[0]["tool"] == "c8"
    assert "c8 crashed" in coverage_run.asks[0]["reason"]
    assert coverage_run.sources[0]["side_pr_candidate"] == "repo jest crashed"


def test_should_ask_about_a_crashed_global_tool_in_a_headless_session_that_has_not_deferred_it(
    tmp_path, monkeypatch
):
    repo, target = repo_with_crashing_jest(tmp_path, monkeypatch)
    install_global_collector(monkeypatch, [], error=ToolError("c8 is not installed"))

    # The entry point `claude -p` sets: no human at the prompt.
    monkeypatch.setenv("CLAUDE_CODE_ENTRYPOINT", "sdk-cli")
    coverage_run = CoverageRun(repo, lazy_tool_map_with_detectors(repo, tmp_path), policy=generous_policy())

    coverage_records_of(tmp_path, target, coverage_run)

    (ask,) = coverage_run.asks
    assert (ask["tool"], ask["metric"]) == ("c8", "coverage")
    assert "c8 is not installed" in ask["reason"]


def test_should_not_count_a_timeout_under_no_go_headroom_as_the_tool_failing():
    verdicts = iter([False, True, True])
    timeouts_seen = []
    policy = TimeoutPolicy(headroom_is_go=lambda: next(verdicts), wait_for_headroom=waiter_recording([]))

    result = policy.run(timing_out_then([None, None, MEASURED_COMPLEXITY], timeouts_seen))

    assert result == MEASURED_COMPLEXITY
    assert len(timeouts_seen) == 3


def test_should_still_retry_after_a_headroom_wait_that_reports_zero_seconds_waited():
    verdicts = iter([False, True, True])
    timeouts_seen = []
    policy = TimeoutPolicy(
        headroom_is_go=lambda: next(verdicts), wait_for_headroom=waiter_recording([], seconds_waited=0)
    )

    result = policy.run(timing_out_then([None, None, MEASURED_COMPLEXITY], timeouts_seen))

    assert result == MEASURED_COMPLEXITY
    assert len(timeouts_seen) == 3


def test_should_send_the_headroom_verdict_line_to_stderr_and_keep_stdout_clean(tmp_path, monkeypatch, capfd):
    stub_headroom_script(tmp_path, monkeypatch, "echo 'HEADROOM=UNKNOWN reason=\"psutil missing\"'; exit 2")

    went_go, _ = wait_for_headroom_script(0)

    captured = capfd.readouterr()
    assert went_go is False
    assert "psutil missing" in captured.err
    assert captured.out == ""


def test_should_return_the_text_of_a_latin_1_file_shown_from_a_revision_instead_of_failing_to_decode_it(tmp_path):
    repo = make_repo(tmp_path, {"readme.txt": "seed\n"})
    (repo / "legacy.txt").write_bytes("caf\xe9 au lait\n".encode("latin-1"))
    commit_all(repo, "add latin-1 file")

    shown = run_command(["git", "show", "HEAD:legacy.txt"], cwd=repo)

    assert shown.stdout == "caf� au lait\n"


def test_should_flag_a_test_file_function_size_against_the_test_function_limit_when_its_function_tool_failed(tmp_path):
    target = Target(Path("tests/test_cart.py"), "python", {4})
    error = FunctionToolError("lizard", "lizard crashed with a traceback")

    (record,) = function_tool_failure_records(
        target, ["size"], error, nothing_deferred_coverage_run(tmp_path)
    )

    assert (record["limit"], record["value"]) == (TEST_FUNCTION_LINES_LIMIT, TEST_FUNCTION_LINES_LIMIT + 1)


def _is_running(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_should_kill_the_child_processes_a_command_spawned_when_it_times_out(tmp_path):
    # A jest run leaves its workers behind when only jest itself
    # is killed, so the whole process group must go.
    pid_file = tmp_path / "child.pid"
    spawns_a_sleeping_child = f"sleep 20 & echo $! > {pid_file}; wait"
    child_pid = None
    try:
        with pytest.raises(subprocess.TimeoutExpired):
            run_command(["bash", "-c", spawns_a_sleeping_child], timeout=1)
        child_pid = int(pid_file.read_text())
        deadline = time.monotonic() + 5
        while _is_running(child_pid) and time.monotonic() < deadline:
            time.sleep(0.1)

        assert not _is_running(child_pid)
    finally:
        if child_pid and _is_running(child_pid):
            os.kill(child_pid, signal.SIGKILL)


def test_should_name_a_dirty_tracked_file_and_an_untracked_file_by_repo_root_path_when_run_from_a_subdirectory(
    tmp_path, monkeypatch
):
    repo = make_repo(tmp_path, {"top.py": "a = 1\n", "sub/inner.py": "b = 1\n"})
    (repo / "top.py").write_text("a = 2\n")
    (repo / "sub" / "new.py").write_text("c = 1\n")
    monkeypatch.chdir(repo / "sub")

    touched = touched_files_since("HEAD")

    assert touched == {"top.py": {1}, "sub/new.py": None}
