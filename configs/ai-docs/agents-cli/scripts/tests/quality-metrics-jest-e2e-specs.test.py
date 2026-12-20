"""The repo jest's coverage of a changed source also counts the
e2e and integration specs that import it, even though the
workspace `test` script keeps those specs out of a plain run.

They run in a jest run of their own, so one that fails or
cannot run never changes the figure the unit specs measured.
The coverage then always reads as deferred; with a tool map,
its tooling ask names the failed specs.
"""

import json
import subprocess
import sys
from pathlib import Path
from types import MappingProxyType

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    SCRIPTS_DIR, coverage_records_of, coverage_run_for, generous_policy, install_stub_tool, make_repo,
)

sys.path.insert(0, str(SCRIPTS_DIR))

from quality_metrics.collection import CoverageRun
from quality_metrics.deferred import DEFERRED_LABEL
from quality_metrics.related_e2e_specs import (
    FAILED_TEST_REASON_MAX_CHARS,
    failed_specs_in_jest_results,
    first_jest_error_line,
)
from quality_metrics.sourcing import run_repo_jest
from quality_metrics.tool_map import record_deferred_tool
from quality_metrics.touched import Target

# Stands in for jest, logging each call's arguments one call
# per line, tab-separated.
#
# - `--showConfig` prints a config ignoring only node_modules.
#
# - `--listTests` lists no related spec.
#
# - A coverage run runs each spec passed after
#   `--runTestsByPath` that no `--testPathIgnorePatterns` value
#   matches, as jest does, and writes the lcov of the specs it
#   ran. With no spec to run it writes no report.
#
# - An e2e or integration spec fails when E2E_FAILS is set,
#   writing jest's `--json` result to `--outputFile`.
#
JEST_STUB = r"""#!/bin/bash
printf '%s\t' "$@" >> "$CALLS_LOG"; echo >> "$CALLS_LOG"
case " $* " in
  *" --showConfig "*) echo '{"configs":[{"testPathIgnorePatterns":["/node_modules/"]}]}'; exit 0;;
  *" --listTests "*) exit 0;;
esac
ignore_patterns=(); paths=(); reading_paths=no
for argument in "$@"; do
  case "$argument" in
    --coverageDirectory=*) report_dir="${argument#--coverageDirectory=}";;
    --outputFile=*) output_file="${argument#--outputFile=}";;
    --testPathIgnorePatterns=*) ignore_patterns+=("${argument#--testPathIgnorePatterns=}");;
    --runTestsByPath) reading_paths=yes;;
    -*) reading_paths=no;;
    *) if [ "$reading_paths" = yes ]; then paths+=("$argument"); fi;;
  esac
done
unit_ran=no; e2e_ran=no; e2e_specs=()
for path in "${paths[@]}"; do
  printf '%s\n' "$path" | grep -Eq '\.(test|spec)\.js$' || continue
  ignored=no
  for pattern in "${ignore_patterns[@]}"; do
    if printf '%s\n' "$path" | grep -Eq -- "$pattern"; then ignored=yes; fi
  done
  [ "$ignored" = yes ] && continue
  if printf '%s\n' "$path" | grep -Eq '\.(e2e|integration)\.'; then
    e2e_ran=yes; e2e_specs+=("$path")
  else
    unit_ran=yes
  fi
done
: > "$report_dir/lcov.info.part"
if [ "$unit_ran" = yes ]; then cat "$UNIT_LCOV" >> "$report_dir/lcov.info.part"; fi
if [ "$e2e_ran" = yes ]; then cat "$E2E_LCOV" >> "$report_dir/lcov.info.part"; fi
if [ "$unit_ran" = yes ] || [ "$e2e_ran" = yes ]; then mv "$report_dir/lcov.info.part" "$report_dir/lcov.info"; fi
if [ "$e2e_ran" = yes ] && [ -n "$E2E_FAILS" ]; then
  if [ -n "$output_file" ]; then
    printf '{"testResults":[{"name":"%s","status":"failed","message":"  \\u001b[1mPrismaClientInitializationError\\u001b[22m: Can'"'"'t reach database server at localhost:5433\\n    at Object.<anonymous>"}]}' \
      "${e2e_specs[0]}" > "$output_file"
  fi
  echo "FAIL ${e2e_specs[0]}" >&2
  echo "Tests:       1 failed, 1 total" >&2
  exit 1
fi
exit 0
"""

# The integrator core workspace's own `test` script, which keeps
# its e2e and integration specs out of a plain `yarn test`.
INTEGRATOR_TEST_SCRIPT = (
    "TZ=UTC NODE_OPTIONS='--experimental-vm-modules' jest "
    r"--testPathIgnorePatterns='.*\.(e2e|integration)\.' --maxWorkers=2"
)

FEES_SOURCE = "module.exports = {\n  fee: () => 5,\n  waiver: () => 0,\n};\n"

# The unit spec runs line 1 of the fees source, the e2e spec
# line 2; neither runs line 3.
UNIT_LCOV = "SF:src/fees.js\nDA:1,1\nDA:2,0\nDA:3,0\nend_of_record\n"
E2E_LCOV = "SF:src/fees.js\nDA:1,0\nDA:2,4\nDA:3,0\nend_of_record\n"

UNIT_HITS = {1: 1, 2: 0, 3: 0}


def fees_workspace(workspace, *, has_unit_spec=True):
    """A jest workspace whose fees source has an e2e spec
    importing it, an unrelated e2e spec, and, when asked, a unit
    spec."""
    files = {
        f"{workspace}jest.config.js": "module.exports = {};\n",
        f"{workspace}package.json": json.dumps({"scripts": {"test": INTEGRATOR_TEST_SCRIPT}}),
        f"{workspace}src/fees.js": FEES_SOURCE,
        f"{workspace}src/cart.js": "module.exports = { total: () => 1 };\n",
        f"{workspace}test/checkout.e2e.spec.js": "const { fee } = require('../src/fees');\n",
        f"{workspace}test/cart.integration.spec.js": "const { total } = require('../src/cart');\n",
    }
    if has_unit_spec:
        files[f"{workspace}test/fees.test.js"] = "const { fee } = require('../src/fees');\n"
    return files


class JestCalls:
    """The jest calls one run made."""

    def __init__(self, calls_log):
        self.calls = [line.rstrip("\t").split("\t") for line in calls_log.read_text().splitlines()]

    def coverage_runs(self):
        return [call for call in self.calls if "--coverage" in call]


@pytest.fixture
def jest_stub(tmp_path, monkeypatch):
    """Installs the stub as jest, returning its call log reader;
    `e2e_fails` makes each e2e spec fail."""

    def install(e2e_fails=False):
        return install_fees_jest(tmp_path, monkeypatch, e2e_fails=e2e_fails)

    return install


def install_fees_jest(tmp_path, monkeypatch, *, e2e_fails=False):
    calls_log = tmp_path / "calls.log"
    calls_log.touch()
    unit_lcov, e2e_lcov = tmp_path / "unit.lcov", tmp_path / "e2e.lcov"
    unit_lcov.write_text(UNIT_LCOV)
    e2e_lcov.write_text(E2E_LCOV)
    monkeypatch.setenv("CALLS_LOG", str(calls_log))
    monkeypatch.setenv("UNIT_LCOV", str(unit_lcov))
    monkeypatch.setenv("E2E_LCOV", str(e2e_lcov))
    if e2e_fails:
        monkeypatch.setenv("E2E_FAILS", "1")
    install_stub_tool(tmp_path, monkeypatch, "jest", JEST_STUB)
    return lambda: JestCalls(calls_log)


@pytest.fixture(scope="class")
def passing_fees_jest_run(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("passing-fees-jest")
    with pytest.MonkeyPatch.context() as monkeypatch:
        repo = make_repo(tmp_path, fees_workspace("pkg/"))
        calls = install_fees_jest(tmp_path, monkeypatch)
        run = run_repo_jest(repo, changed_paths=["pkg/src/fees.js"])
        return (
            repo,
            MappingProxyType(run["hits_by_file"]["pkg/src/fees.js"]),
            tuple(tuple(call) for call in calls().coverage_runs()),
        )


@pytest.fixture(scope="class")
def failing_fees_jest_run(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("failing-fees-jest")
    with pytest.MonkeyPatch.context() as monkeypatch:
        repo = make_repo(tmp_path, fees_workspace("pkg/"))
        install_fees_jest(tmp_path, monkeypatch, e2e_fails=True)
        run = run_repo_jest(repo, changed_paths=["pkg/src/fees.js"])
        return (
            MappingProxyType(run["hits_by_file"]["pkg/src/fees.js"]),
            run["exit_class"],
            tuple(MappingProxyType(spec) for spec in run["failed_related_specs"]),
        )


@pytest.fixture(scope="class")
def failed_e2e_coverage(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("failed-e2e-coverage")
    with pytest.MonkeyPatch.context() as monkeypatch:
        repo = make_repo(tmp_path, fees_workspace(""))
        install_fees_jest(tmp_path, monkeypatch, e2e_fails=True)
        coverage_run = coverage_run_for(repo, tmp_path, changed_files={"src/fees.js": "js"})
        target = Target(repo / "src/fees.js", "js", None, repo_path="src/fees.js")
        records = coverage_records_of(tmp_path, target, coverage_run)
        (ask,) = coverage_run.asks
        return (
            ask["tool"], ask["metric"], ask["reason"],
            tuple(MappingProxyType(spec) for spec in ask["failed_specs"]),
            tuple((record["value"], record.get("label")) for record in records),
        )


class TestE2eSpecsImportingAChangedSource:
    def test_should_count_the_lines_an_e2e_spec_importing_the_changed_source_runs_beside_the_unit_spec_lines(
        self, passing_fees_jest_run
    ):
        _, hits, _ = passing_fees_jest_run
        assert hits == {1: 1, 2: 4, 3: 0}

    def test_should_count_an_e2e_spec_that_is_the_only_spec_importing_the_changed_source(
        self, tmp_path, jest_stub
    ):
        repo = make_repo(tmp_path, fees_workspace("pkg/", has_unit_spec=False))
        jest_stub()

        run = run_repo_jest(repo, changed_paths=["pkg/src/fees.js"])

        assert run["hits_by_file"]["pkg/src/fees.js"] == {1: 0, 2: 4, 3: 0}

    def test_should_never_run_an_e2e_or_integration_spec_that_imports_no_changed_source(
        self, passing_fees_jest_run
    ):
        repo, _, coverage_runs = passing_fees_jest_run
        ran_paths = [argument for call in coverage_runs for argument in call]
        assert str(repo / "pkg/test/checkout.e2e.spec.js") in ran_paths
        assert str(repo / "pkg/test/cart.integration.spec.js") not in ran_paths

    def test_should_run_the_e2e_specs_one_at_a_time_since_they_share_one_test_database(
        self, passing_fees_jest_run
    ):
        _, _, coverage_runs = passing_fees_jest_run
        (e2e_run,) = [call for call in coverage_runs if any(".e2e." in argument for argument in call)]
        assert "--runInBand" in e2e_run


class TestE2eSpecsThatFailOrCannotRun:
    def test_should_keep_the_unit_spec_coverage_when_an_e2e_spec_importing_the_changed_source_fails(
        self, failing_fees_jest_run
    ):
        hits, exit_class, _ = failing_fees_jest_run
        assert hits == UNIT_HITS
        assert exit_class == "passed"

    def test_should_name_the_failed_e2e_spec_and_the_line_saying_why_it_failed(self, failing_fees_jest_run):
        _, _, failed_specs = failing_fees_jest_run
        assert failed_specs == ({
            "spec": "pkg/test/checkout.e2e.spec.js",
            "reason": "PrismaClientInitializationError: Can't reach database server at localhost:5433",
        },)

    def test_should_keep_the_unit_spec_coverage_and_name_every_e2e_spec_when_the_e2e_run_times_out(
        self, tmp_path, monkeypatch, jest_stub
    ):
        repo = make_repo(tmp_path, fees_workspace("pkg/"))
        jest_stub()

        # Only the e2e run times out, raised by the stub
        # itself, so setup calls never race a short limit.
        timed_e2e_runs(monkeypatch, spec_that_hangs="checkout.e2e.spec.js")

        run = run_repo_jest(repo, timeout_seconds=E2E_RUN_BUDGET_SECONDS, changed_paths=["pkg/src/fees.js"])

        assert run["hits_by_file"]["pkg/src/fees.js"] == UNIT_HITS
        (failed,) = run["failed_related_specs"]
        assert failed["spec"] == "pkg/test/checkout.e2e.spec.js"
        assert "timed out" in failed["reason"]

    def test_should_raise_one_tooling_ask_naming_the_failed_e2e_spec_while_jest_is_not_deferred(
        self, failed_e2e_coverage
    ):
        tool, metric, reason, failed_specs, _ = failed_e2e_coverage
        assert (tool, metric) == ("jest", "coverage")
        assert failed_specs == ({
            "spec": "test/checkout.e2e.spec.js",
            "reason": "PrismaClientInitializationError: Can't reach database server at localhost:5433",
        },)
        assert reason.startswith("1 e2e or integration spec importing a changed file")

    def test_should_score_the_coverage_as_deferred_rather_than_the_unit_spec_figure_while_the_failed_e2e_spec_ask_is_open(
        self, failed_e2e_coverage
    ):
        _, _, _, _, records = failed_e2e_coverage
        assert records == ((0, DEFERRED_LABEL),)

    def test_should_score_the_coverage_as_deferred_rather_than_the_unit_spec_figure_once_jest_is_deferred_in_the_batch(
        self, tmp_path, jest_stub
    ):
        repo = make_repo(tmp_path, fees_workspace(""))
        jest_stub(e2e_fails=True)
        coverage_run = coverage_run_for(repo, tmp_path, changed_files={"src/fees.js": "js"})
        tool_map = coverage_run.tool_map
        assert tool_map is not None
        record_deferred_tool(tool_map.repo, tool_map.base_sha, "jest", tool_map.session_id, tool_map.map_dir)
        target = Target(repo / "src/fees.js", "js", None, repo_path="src/fees.js")

        records = coverage_records_of(tmp_path, target, coverage_run)

        assert [(record["value"], record.get("label")) for record in records] == [(0, DEFERRED_LABEL)]
        assert coverage_run.asks == []


# A jest `toEqual` failure message as `--json` writes it: the
# matcher line, the diff header, context lines, the differing
# value lines, then the stack frames, all in ANSI colour.
FEE_MISMATCH_MESSAGE = (
    "Error: \x1b[2mexpect(\x1b[22m\x1b[31mreceived\x1b[39m\x1b[2m).\x1b[22mtoEqual\x1b[2m(\x1b[22m"
    "\x1b[32mexpected\x1b[39m\x1b[2m) // deep equality\x1b[22m\n"
    "\n"
    "\x1b[32m- Expected  - 1\x1b[39m\n"
    "\x1b[31m+ Received  + 1\x1b[39m\n"
    "\n"
    "\x1b[2m  Object {\x1b[22m\n"
    '\x1b[32m-   "fee": 6,\x1b[39m\n'
    '\x1b[31m+   "fee": 5,\x1b[39m\n'
    '\x1b[2m    "total": 5,\x1b[22m\n'
    '\x1b[2m    "waiver": 0,\x1b[22m\n'
    "\x1b[2m  }\x1b[22m\n"
    "    at Object.<anonymous> (/repo/pkg/test/checkout.e2e.spec.js:12:41)\n"
    "    at Promise.then.completed (/repo/node_modules/jest-circus/build/utils.js:298:28)"
)

FEE_MISMATCH_LINES = (
    "Error: expect(received).toEqual(expected) // deep equality"
    ' | - Expected  - 1 | + Received  + 1 | -   "fee": 6, | +   "fee": 5,'
)

CHECKOUT_FEE_TEST = "checkout charges the shipping fee on a paid order"


def checkout_spec_results(repo, tmp_path, assertion_results):
    """A jest `--json` results file whose checkout e2e spec
    failed with `assertion_results`."""
    results_path = tmp_path / "results.json"
    results_path.write_text(json.dumps({"testResults": [{
        "name": str(repo / "pkg/test/checkout.e2e.spec.js"),
        "status": "failed",
        "message": f"  \x1b[1m● {CHECKOUT_FEE_TEST}\x1b[22m\n\n    expect(received).toEqual(expected) // deep equality",
        "assertionResults": assertion_results,
    }]}))
    return results_path


class TestFailedE2eSpecNamesItsFailingTest:
    def test_should_name_the_failing_test_and_the_expected_and_received_values_that_differed(self, tmp_path):
        results_path = checkout_spec_results(tmp_path, tmp_path, [
            {"fullName": "checkout refunds the fee", "status": "passed", "failureMessages": []},
            {"fullName": CHECKOUT_FEE_TEST, "status": "failed", "failureMessages": [FEE_MISMATCH_MESSAGE]},
        ])

        (failed,) = failed_specs_in_jest_results(tmp_path, results_path)

        assert failed == {
            "spec": "pkg/test/checkout.e2e.spec.js",
            "reason": f'test "{CHECKOUT_FEE_TEST}" failed: {FEE_MISMATCH_LINES}',
        }

    def test_should_count_the_failing_tests_and_name_the_first_when_several_fail_in_one_spec(self, tmp_path):
        results_path = checkout_spec_results(tmp_path, tmp_path, [
            {"fullName": CHECKOUT_FEE_TEST, "status": "failed", "failureMessages": [FEE_MISMATCH_MESSAGE]},
            {"fullName": "checkout waives the fee for a school", "status": "failed", "failureMessages": ["Error: boom"]},
        ])

        (failed,) = failed_specs_in_jest_results(tmp_path, results_path)

        assert failed["reason"] == f'2 tests failed, first "{CHECKOUT_FEE_TEST}": {FEE_MISMATCH_LINES}'

    def test_should_keep_the_reason_on_one_bounded_line_when_the_diff_runs_long(self, tmp_path):
        many_lines = "".join(f'-   "fee{index}": 6,\n+   "fee{index}": 5,\n' for index in range(200))
        results_path = checkout_spec_results(tmp_path, tmp_path, [
            {"fullName": CHECKOUT_FEE_TEST, "status": "failed", "failureMessages": [f"Error: diff\n{many_lines}"]},
        ])

        (failed,) = failed_specs_in_jest_results(tmp_path, results_path)

        assert "\n" not in failed["reason"]
        assert 200 < len(failed["reason"]) <= FAILED_TEST_REASON_MAX_CHARS

    @pytest.mark.parametrize("assertion_result, reason", [
        (
            {"fullName": CHECKOUT_FEE_TEST, "status": "failed", "failureMessages": []},
            f'test "{CHECKOUT_FEE_TEST}" failed: jest gave no failure message',
        ),
        (
            {"fullName": None, "status": "failed", "failureMessages": [{"matcher": "toEqual"}]},
            'test "a test jest gave no name" failed: jest gave no failure message',
        ),
    ], ids=["no failure message", "out-of-domain name and message values"])
    def test_should_still_name_a_failing_test_whose_failure_message_or_name_jest_left_out(
        self, tmp_path, assertion_result, reason
    ):
        results_path = checkout_spec_results(tmp_path, tmp_path, [assertion_result])

        (failed,) = failed_specs_in_jest_results(tmp_path, results_path)

        assert failed["reason"] == reason

    def test_should_quote_the_spec_load_error_when_no_test_in_the_spec_failed(self, tmp_path):
        results_path = checkout_spec_results(tmp_path, tmp_path, [])

        (failed,) = failed_specs_in_jest_results(tmp_path, results_path)

        assert failed["reason"] == "expect(received).toEqual(expected) // deep equality"


# jest's words for a run that captured a console.log before a
# test failed: the bold `● Console` heading over the captured
# output, then the failing test's own heading.
JEST_CONSOLE_THEN_FAILURE_OUTPUT = """PASS src/orders.test.js
FAIL src/queue.test.js
  \x1b[1m● Console\x1b[22m

    console.log
      Connecting to LocalStack at http://localhost:4566

      at Object.<anonymous> (src/queue.js:12:11)

  \x1b[1m\x1b[31m● QueuePublisher › publishes the order to SQS\x1b[39m\x1b[22m

    expect(received).toBe(expected) // Object.is equality

Tests:       1 failed, 7 passed, 8 total
"""


class TestFirstJestErrorLine:
    def test_should_name_the_failing_test_rather_than_the_console_output_jest_printed_before_it(self):
        assert first_jest_error_line(JEST_CONSOLE_THEN_FAILURE_OUTPUT) == "● QueuePublisher › publishes the order to SQS"

    def test_should_find_no_error_line_when_jest_printed_only_console_output_and_no_failing_test(self):
        console_only = (
            "FAIL src/queue.test.js\n"
            "  \x1b[1m● Console\x1b[22m\n"
            "\n"
            "    console.log\n"
            "      Connecting to LocalStack at http://localhost:4566\n"
            "\n"
            "Tests:       1 failed, 7 passed, 8 total\n"
        )

        assert first_jest_error_line(console_only) is None


# How long one e2e spec's jest run takes, against the budget
# each run is given: one spec fits it, all three together do
# not.
E2E_SPEC_RUN_SECONDS = 4
E2E_RUN_BUDGET_SECONDS = 10

# How many times each e2e spec importing the fees source runs
# its line 2.
LINE_TWO_HITS_BY_E2E_SPEC = {"checkout.e2e.spec.js": 1, "refunds.e2e.spec.js": 2, "payouts.integration.spec.js": 4}


def fees_workspace_with_three_e2e_specs():
    """A jest workspace whose fees source has a unit spec and
    three e2e or integration specs importing it."""
    files = fees_workspace("pkg/")
    for spec in LINE_TWO_HITS_BY_E2E_SPEC:
        files[f"pkg/test/{spec}"] = "const { fee } = require('../src/fees');\n"
    return files


def timed_e2e_runs(monkeypatch, spec_that_hangs=None):
    """Stands in for every e2e jest run, which takes
    E2E_SPEC_RUN_SECONDS per spec it runs, never ends for
    `spec_that_hangs`, and writes the lcov of the specs it ran.

    The run raises the timeout itself, so the outcome never
    depends on how long a stub takes to start under load. Every
    other command, the unit spec run included, goes to the real
    runner.
    """
    from quality_metrics import tools

    def run_command(command, *args, timeout=None, **options):
        if "--runInBand" not in command:
            return tools.run_command(command, *args, timeout=timeout, **options)
        assert timeout is not None, "every e2e jest run carries a timeout"
        spec_names = [Path(spec).name for spec in command[command.index("--runTestsByPath") + 1:]]
        if spec_that_hangs in spec_names or E2E_SPEC_RUN_SECONDS * len(spec_names) > timeout:
            raise subprocess.TimeoutExpired(command, timeout)
        (report_dir,) = [argument.split("=", 1)[1] for argument in command if argument.startswith("--coverageDirectory=")]
        line_two_hits = sum(LINE_TWO_HITS_BY_E2E_SPEC[name] for name in spec_names)
        lcov = f"SF:src/fees.js\nDA:1,0\nDA:2,{line_two_hits}\nDA:3,0\nend_of_record\n"
        (Path(report_dir) / "lcov.info").write_text(lcov)
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr("quality_metrics.sourcing.run_command", run_command)


@pytest.fixture(scope="class")
def timed_out_refunds_spec(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("timed-out-refunds-spec")
    with pytest.MonkeyPatch.context() as monkeypatch:
        repo = make_repo(tmp_path, fees_workspace_with_three_e2e_specs())
        install_fees_jest(tmp_path, monkeypatch)
        timed_e2e_runs(monkeypatch, spec_that_hangs="refunds.e2e.spec.js")
        run = run_repo_jest(repo, timeout_seconds=E2E_RUN_BUDGET_SECONDS, changed_paths=["pkg/src/fees.js"])
        return (
            tuple(MappingProxyType(spec) for spec in run["failed_related_specs"]),
            MappingProxyType(run["hits_by_file"]["pkg/src/fees.js"]),
        )


class TestE2eSpecsEachUnderItsOwnTimeBudget:
    def test_should_count_every_e2e_spec_that_fits_the_budget_alone_though_together_they_exceed_it(
        self, tmp_path, monkeypatch, jest_stub
    ):
        repo = make_repo(tmp_path, fees_workspace_with_three_e2e_specs())
        jest_stub()
        timed_e2e_runs(monkeypatch)

        run = run_repo_jest(repo, timeout_seconds=E2E_RUN_BUDGET_SECONDS, changed_paths=["pkg/src/fees.js"])

        assert run["failed_related_specs"] == []
        assert run["hits_by_file"]["pkg/src/fees.js"] == {1: 1, 2: 7, 3: 0}

    def test_should_name_only_the_e2e_spec_that_ran_out_of_time(self, timed_out_refunds_spec):
        failed_specs, _ = timed_out_refunds_spec
        assert failed_specs == ({
            "spec": "pkg/test/refunds.e2e.spec.js",
            "reason": f"jest timed out at {E2E_RUN_BUDGET_SECONDS}s",
        },)

    def test_should_count_no_e2e_spec_lines_when_one_e2e_spec_ran_out_of_time_while_the_others_passed(
        self, timed_out_refunds_spec
    ):
        _, hits = timed_out_refunds_spec
        assert hits == UNIT_HITS


@pytest.fixture
def repo_jest_with_no_tool_map(monkeypatch):
    """Has the repo jest measure js coverage in a run with no
    tool map.

    No public input reaches that state today: with no tool map,
    `source_for` picks the global c8 for js. The guard still
    covers it, so a later source choice cannot reopen the gap.
    """
    from quality_metrics import collection

    def repo_jest_source(metric, tool_map, language):
        return {"metric": metric, "source": {"kind": "repo", "tool": "jest"}, "side_pr_candidate": None}

    monkeypatch.setattr(collection, "source_for", repo_jest_source)


class TestRepoJestWithNoToolMap:
    def test_should_score_the_coverage_as_deferred_with_no_ask_when_an_e2e_spec_importing_the_changed_source_fails(
        self, tmp_path, jest_stub, repo_jest_with_no_tool_map
    ):
        repo = make_repo(tmp_path, fees_workspace(""))
        jest_stub(e2e_fails=True)
        coverage_run = CoverageRun(repo, None, changed_files={"src/fees.js": "js"}, policy=generous_policy())
        target = Target(repo / "src/fees.js", "js", None, repo_path="src/fees.js")

        records = coverage_records_of(tmp_path, target, coverage_run)

        assert [(record["value"], record.get("label")) for record in records] == [(0, DEFERRED_LABEL)]
        assert coverage_run.asks == []

    def test_should_score_the_unit_and_e2e_spec_coverage_when_every_e2e_spec_importing_the_changed_source_passes(
        self, tmp_path, jest_stub, repo_jest_with_no_tool_map
    ):
        repo = make_repo(tmp_path, fees_workspace(""))
        jest_stub()
        coverage_run = CoverageRun(repo, None, changed_files={"src/fees.js": "js"}, policy=generous_policy())
        target = Target(repo / "src/fees.js", "js", None, repo_path="src/fees.js")

        records = coverage_records_of(tmp_path, target, coverage_run)

        assert [record["value"] for record in records] == [pytest.approx(100 * 2 / 3)]
