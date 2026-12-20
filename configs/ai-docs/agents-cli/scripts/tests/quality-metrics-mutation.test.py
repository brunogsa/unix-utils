"""The soft mutation metric for JS/TS changed lines: a deadline
that kills a whole process group, a per-file batch loop that
lists what the budget never reached, and Stryker's report read
back as surviving mutants.
"""

import copy
import json
import os
import re
import subprocess
import sys
import time
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import SCRIPTS_DIR
from shell_stub import write_shell_stub

sys.path.insert(0, str(SCRIPTS_DIR))

import pytest

from quality_metrics import deadline, mutation, mutation_budget
from quality_metrics.cannot_run import cannot_run_ask
from quality_metrics.deadline import DeadlineResult, run_until
from quality_metrics.deferred import DEFERRED_LABEL
from quality_metrics.mutation import (
    STRYKER,
    BatchResult,
    StrykerTools,
    estimate_javascript_file,
    jest_runner_options,
    measure_javascript_mutation,
    related_tests,
    run_stryker_batch,
    stryker_config,
    survivors_from_report,
)
from quality_metrics.mutation_budget import (
    ASSUMED_MUTANTS_PER_LINE,
    BaselineDeadlineExceeded,
    ESTIMATE_FORMULA,
    TEST_TIME_SOURCE,
    MutationBudget,
    MutationEstimate,
    NO_TIME_TO_ESTIMATE,
    expired_budget_split,
    split_by_budget,
)
from quality_metrics.sourcing import MAX_RELATED_SPECS_PER_SOURCE
from quality_metrics.tools import ToolError

PRICE_SOURCE = """function discount(total) {
  if (total > 100) {
    return total - 10;
  }
  return total;
}

function label(total) {
  return total > 100 ? "big" : "small";
}

module.exports = { discount, label };
"""

PRICE_CHECK = """const { discount } = require("./src/price");
if (discount(150) !== 140 || discount(50) !== 50) process.exit(1);
"""


def survivor(path, line):
    return {
        "file": path, "line": line, "metric": "mutation", "value": 1,
        "limit": 0, "scope": "file", "mutator": "EqualityOperator",
        "replacement": "total >= 100", "status": "survived",
    }


def process_is_gone(pid):
    for _ in range(40):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    return False


@pytest.fixture(scope="module")
def real_report(tmp_path_factory):
    """A report written by the real Stryker 10.1.1 (its command
    runner, since the schema is the same for every runner) over
    a 15-mutant file."""
    project = tmp_path_factory.mktemp("stryker-project")
    (project / "src").mkdir()
    (project / "src/price.js").write_text(PRICE_SOURCE)
    (project / "check.js").write_text(PRICE_CHECK)
    report_path = project / "report.json"
    config = {
        "testRunner": "command", "commandRunner": {"command": "node check.js"},
        "mutate": ["src/price.js"], "coverageAnalysis": "off",
        "reporters": ["json"], "jsonReporter": {"fileName": str(report_path)},
        "concurrency": 2,
    }
    (project / "stryker.json").write_text(json.dumps(config))
    subprocess.run([str(STRYKER), "run", "stryker.json"], cwd=project, check=True, capture_output=True)
    return json.loads(report_path.read_text())


class TestRunUntil:
    def test_expired_deadline_preserves_captured_output_from_the_killed_process(self, tmp_path, monkeypatch):
        process = Mock(pid=4571)
        process.communicate.side_effect = [
            subprocess.TimeoutExpired("worker", 0), ("last completed row\n", "worker warning\n"),
        ]
        popen = Mock(return_value=process)
        kill_group = Mock()
        monkeypatch.setattr(deadline, "subprocess", SimpleNamespace(
            Popen=popen, PIPE=subprocess.PIPE, TimeoutExpired=subprocess.TimeoutExpired,
        ))
        monkeypatch.setattr(deadline, "time", SimpleNamespace(monotonic=lambda: 10.0))
        monkeypatch.setattr(deadline, "os", SimpleNamespace(killpg=kill_group))

        result = run_until(["worker"], 9.0, tmp_path, None)

        assert result.killed
        process.communicate.assert_any_call(timeout=0.0)
        assert result.stdout == "last completed row\n"
        assert result.stderr == "worker warning\n"
        kill_group.assert_called_once_with(process.pid, deadline.signal.SIGKILL)

    def test_kills_a_sleeping_grandchild_once_the_deadline_passes(self, tmp_path):
        pid_file = tmp_path / "grandchild.pid"
        script = f"sleep 300 & echo $! > {pid_file}; wait"

        result = run_until(["sh", "-c", script], time.monotonic() + 1, tmp_path, None)

        assert result.killed
        assert process_is_gone(int(pid_file.read_text()))

    @pytest.mark.parametrize("seconds", [30, float("inf")], ids=["finite-deadline", "no-deadline"])
    def test_reports_the_exit_code_and_output_of_a_command_that_finishes_in_time(self, tmp_path, seconds):
        try:
            result = run_until(["sh", "-c", "echo done; exit 3"], time.monotonic() + seconds, tmp_path, None)
        except OverflowError as error:
            result = error

        assert isinstance(result, DeadlineResult), f"Expected completed command results, got {result!r}"
        assert not result.killed
        assert result.returncode == 3
        assert result.stdout == "done\n"


class TestBatchBudget:
    def test_keeps_a_finished_batch_and_lists_the_killed_and_unstarted_ones_as_not_run(self):
        calls = []

        def run_batch(tree, path, ranges, deadline):
            calls.append(path)
            if path == "a.js":
                return BatchResult(killed=2, survivors=[survivor("a.js", 2)])
            return None

        changed = {"c.js": [(2, 4)], "b.js": [(5, 9), (20, 21)], "a.js": [(1, 3), (7, 7)]}
        deadline = time.monotonic() + 60
        result = measure_javascript_mutation(Path("/tree"), changed, deadline, run_batch=run_batch)

        assert calls == ["a.js", "b.js"]
        assert result["surviving_mutants"] == [survivor("a.js", 2)]
        assert result["mutants_not_run"] == [
            {"file": "b.js", "lines": "5-9", "label": "not run (budget)"},
            {"file": "b.js", "lines": "20-21", "label": "not run (budget)"},
            {"file": "c.js", "lines": "2-4", "label": "not run (budget)"},
        ]
        assert result["mutation_summary"] == {"killed": 2, "survived": 1, "not_run_ranges": 3}


class TestStrykerReport:
    def test_keeps_only_survivors_on_changed_lines_of_a_real_report(self, real_report):
        killed, survivors = survivors_from_report(real_report, "src/price.js", [(2, 3)])

        assert killed == 5
        assert survivors == [{
            "file": "src/price.js", "line": 2, "metric": "mutation", "value": 1,
            "limit": 0, "scope": "file", "mutator": "EqualityOperator",
            "replacement": "total >= 100", "status": "survived",
        }]

    def test_maps_every_stryker_status_to_survived_no_coverage_killed_or_dropped(self, real_report):
        report = copy.deepcopy(real_report)
        by_id = {m["id"]: m for m in report["files"]["src/price.js"]["mutants"]}
        by_id["8"]["status"] = "NoCoverage"
        by_id["9"]["status"] = "Timeout"
        by_id["10"]["status"] = "CompileError"
        by_id["11"]["status"] = "RuntimeError"

        killed, survivors = survivors_from_report(report, "src/price.js", [(9, 9)])

        assert killed == 1
        assert {(s["mutator"], s["replacement"], s["status"]) for s in survivors} == {
            ("ConditionalExpression", "true", "no coverage"),
            ("StringLiteral", '""', "survived"),
        }
        assert len(survivors) == 3

    def test_lists_one_no_related_test_entry_and_never_starts_stryker_for_a_file_no_test_reaches(self, tmp_path):
        def never_run(*arguments, **keywords):
            raise AssertionError("Stryker must not start")

        result = run_stryker_batch(
            tmp_path, "src/orphan.js", [(4, 8), (12, 12)], time.monotonic() + 60,
            tools=StrykerTools(list_tests=lambda tree, path: [], run=never_run),
        )

        assert result is not None
        assert result.killed == 0
        assert [(s["file"], s["line"], s["status"]) for s in result.survivors] == [
            ("src/orphan.js", 4, "no related test"),
        ]

    def test_pins_stryker_to_the_changed_ranges(self, tmp_path):
        config = stryker_config(
            path="src/price.js", ranges=[(2, 3), (9, 9)],
            jest_options=jest_runner_options(tests=["/repo/src/price [v2].test.js"], config_file="jest.config.js"),
            report_path=tmp_path / "r.json", minutes_left=4.2,
        )

        assert config["testRunner"] == "jest"
        assert config["jest"]["enableFindRelatedTests"] is True
        assert config["mutate"] == ["src/price.js:2-3", "src/price.js:9-9"]
        assert config["coverageAnalysis"] == "perTest"
        assert config["reporters"] == ["json"]
        assert config["jsonReporter"]["fileName"] == str(tmp_path / "r.json")
        assert config["concurrency"] == 2
        assert config["dryRunTimeoutMinutes"] == 5

    def test_returns_nothing_for_a_stryker_killed_at_the_deadline(self, tmp_path):
        killed_run = Mock(return_value=DeadlineResult(killed=True))

        result = run_stryker_batch(
            tmp_path, "src/price.js", [(1, 2)], time.monotonic() + 60,
            tools=StrykerTools(list_tests=lambda tree, path: ["/t.test.js"], run=killed_run),
        )

        assert result is None

    def test_raises_a_tool_error_when_stryker_crashes_without_a_report(self, tmp_path):
        crashed = Mock(return_value=DeadlineResult(killed=False, returncode=1, stderr="boom"))

        with pytest.raises(ToolError, match="boom"):
            run_stryker_batch(
                tmp_path, "src/price.js", [(1, 2)], time.monotonic() + 60,
                tools=StrykerTools(list_tests=lambda tree, path: ["/t.test.js"], run=crashed),
            )

    # With allowEmpty, a dry run that runs no test ends Stryker
    # with exit 0 and no report, so nothing measured the file.
    def test_reports_a_file_whose_related_tests_ran_nothing_as_having_no_related_test(self, tmp_path):
        ran_nothing = Mock(return_value=DeadlineResult(killed=False, returncode=0))

        result = run_stryker_batch(
            tmp_path, "src/types.ts", [(1, 40)], time.monotonic() + 60,
            tools=StrykerTools(list_tests=lambda tree, path: ["/src/types.test.ts"], run=ran_nothing),
        )

        assert result is not None
        assert result.killed == 0
        assert [(s["file"], s["line"], s["status"]) for s in result.survivors] == [
            ("src/types.ts", 1, "no related test"),
        ]


# Stands in for the repo's installed jest: logs its real cwd,
# its arguments and TZ, then lists the specs RELATED_SPECS_FILE
# names.
JEST_LISTING_STUB = """#!/bin/sh
{ pwd -P; printf '%s\\t' "$@"; echo; echo "TZ=$TZ"; } >> "$JEST_CALLS_LOG"
cat "$RELATED_SPECS_FILE"
"""

WORKSPACE_FILES = {
    "core/jest.config.js": "module.exports = {};\n",
    "core/package.json": json.dumps({"scripts": {"test": "TZ=UTC jest --maxWorkers=2"}}),
    "core/src/price.ts": PRICE_SOURCE,
}


def write_tree(root, files):
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


@pytest.fixture
def workspace_tree(tmp_path, monkeypatch):
    """A monorepo tree whose jest lives only in its own
    node_modules/.bin, with PATH holding no jest; returns the
    tree, the jest calls log and the related-specs file."""
    tree = write_tree(tmp_path / "tree", WORKSPACE_FILES)
    install_stub(tree, "jest", JEST_LISTING_STUB)
    calls_log, related_specs_file = tmp_path / "jest-calls.log", tmp_path / "related-specs.txt"
    related_specs_file.write_text("")
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setenv("JEST_CALLS_LOG", str(calls_log))
    monkeypatch.setenv("RELATED_SPECS_FILE", str(related_specs_file))
    return tree, calls_log, related_specs_file


class TestRelatedTests:
    def test_lists_the_related_specs_with_the_repo_jest_when_no_jest_is_on_path(self, workspace_tree):
        tree, _, related_specs_file = workspace_tree
        spec = write_tree(tree, {"core/test/checkout.spec.ts": "require('../src/price');\n"}) / "core/test/checkout.spec.ts"
        related_specs_file.write_text(f"{os.path.realpath(spec)}\n")

        assert related_tests(tree, "core/src/price.ts") == [os.path.realpath(spec)]

    def test_lists_the_related_specs_from_the_changed_files_workspace_with_its_test_script_env(self, workspace_tree):
        tree, calls_log, _ = workspace_tree

        related_tests(tree, "core/src/price.ts")

        run_dir, arguments, timezone = calls_log.read_text().splitlines()
        assert run_dir == os.path.realpath(tree / "core")
        assert "--findRelatedTests" in arguments.split("\t")
        assert timezone == "TZ=UTC"

    def test_takes_the_spec_named_after_the_changed_source_without_asking_jest(self, workspace_tree):
        tree, calls_log, _ = workspace_tree
        write_tree(tree, {"core/src/price.spec.ts": "require('./price');\n"})

        specs = related_tests(tree, "core/src/price.ts")

        assert specs == [os.path.realpath(tree / "core/src/price.spec.ts")]
        assert not calls_log.exists()

    def test_leaves_out_the_related_specs_the_workspace_test_script_ignores(self, workspace_tree):
        tree, _, related_specs_file = workspace_tree
        test_script = r"TZ=UTC jest --testPathIgnorePatterns='.*\.(e2e|integration)\.' --maxWorkers=2"
        write_tree(tree, {"core/package.json": json.dumps({"scripts": {"test": test_script}})})
        unit_spec, e2e_spec = f"{tree}/core/test/checkout.spec.ts", f"{tree}/core/test/checkout.e2e.spec.ts"
        related_specs_file.write_text(f"{unit_spec}\n{e2e_spec}\n")

        assert related_tests(tree, "core/src/price.ts") == [os.path.realpath(unit_spec)]

    def test_lists_no_spec_for_a_source_more_specs_exercise_than_the_cap(self, workspace_tree):
        tree, _, related_specs_file = workspace_tree
        over_cap = MAX_RELATED_SPECS_PER_SOURCE + 1
        related_specs_file.write_text("".join(f"{tree}/core/test/flow-{n}.spec.ts\n" for n in range(over_cap)))

        assert related_tests(tree, "core/src/price.ts") == []


class FakeStryker:
    """Stands in for `run_until` running Stryker: records the
    call, keeps the config it was given, and writes a report
    keyed by the workspace-relative path, as Stryker run from
    that workspace does."""

    REPORT_KEY = "src/price.ts"

    def __init__(self):
        self.cwd = self.env = self.config = None

    def __call__(self, command, deadline, cwd, env):
        self.cwd, self.env = cwd, env
        self.config = json.loads(Path(command[2]).read_text())
        mutants = [
            {"id": "1", "mutatorName": "EqualityOperator", "replacement": "total >= 100",
             "status": "Survived", "location": {"start": {"line": 2, "column": 7}}},
            {"id": "2", "mutatorName": "ArithmeticOperator", "replacement": "total + 10",
             "status": "Killed", "location": {"start": {"line": 3, "column": 12}}},
        ]
        report = {"files": {self.REPORT_KEY: {"mutants": mutants}}}
        Path(self.config["jsonReporter"]["fileName"]).write_text(json.dumps(report))
        return type("R", (), {"killed": False, "returncode": 0, "stderr": ""})()


@pytest.fixture
def stryker_in_workspace(tmp_path):
    """Runs one batch over core/src/price.ts lines 2-3 in a
    monorepo tree, with a fake Stryker; returns the fake and
    the batch result."""
    tree = write_tree(tmp_path / "tree", WORKSPACE_FILES)
    fake = FakeStryker()
    tools = StrykerTools(list_tests=lambda tree, path: [str(tree / "core/test/price.spec.ts")], run=fake)
    result = run_stryker_batch(tree, "core/src/price.ts", [(2, 3)], time.monotonic() + 60, tools=tools)
    return tree, fake, result


class TestStrykerInJestWorkspace:
    def test_runs_stryker_from_the_changed_files_jest_workspace(self, stryker_in_workspace):
        tree, fake, _ = stryker_in_workspace

        assert Path(fake.cwd) == tree / "core"

    def test_points_the_jest_runner_at_the_workspace_jest_config_file(self, stryker_in_workspace):
        _, fake, _ = stryker_in_workspace

        assert fake.config["jest"]["projectType"] == "custom"
        assert fake.config["jest"]["configFile"] == "jest.config.js"

    def test_mutates_the_changed_ranges_by_their_workspace_relative_path(self, stryker_in_workspace):
        _, fake, _ = stryker_in_workspace

        assert fake.config["mutate"] == ["src/price.ts:2-3"]

    def test_runs_stryker_with_the_workspace_test_script_env_and_the_repo_binaries_on_path(self, stryker_in_workspace):
        tree, fake, _ = stryker_in_workspace

        assert fake.env["TZ"] == "UTC"
        assert fake.env["PATH"].startswith(f"{tree / 'node_modules/.bin'}{os.pathsep}")

    def test_reads_the_workspace_keyed_report_back_under_the_repo_relative_path(self, stryker_in_workspace):
        _, _, result = stryker_in_workspace

        assert result.killed == 1
        assert [(s["file"], s["line"], s["status"]) for s in result.survivors] == [
            ("core/src/price.ts", 2, "survived"),
        ]

    def test_keeps_the_jest_runner_config_unchanged_for_a_jest_workspace(self, stryker_in_workspace):
        tree, fake, _ = stryker_in_workspace
        spec = str(tree / "core/test/price.spec.ts")

        config = {name: value for name, value in fake.config.items() if name != "jsonReporter"}

        assert config == {
            "testRunner": "jest",
            "jest": {
                "projectType": "custom",
                "enableFindRelatedTests": True,
                "config": {"testMatch": None, "testRegex": [f"^{re.escape(spec)}$"], "workerIdleMemoryLimit": None},
                "configFile": "jest.config.js",
            },
            "inPlace": True,
            "allowEmpty": True,
            "mutate": ["src/price.ts:2-3"],
            "coverageAnalysis": "perTest",
            "reporters": ["json"],
            "concurrency": 2,
            "dryRunTimeoutMinutes": 1,
        }


VITEST_PACKAGE_JSON = json.dumps({"scripts": {"test": "TZ=UTC vitest run"}, "devDependencies": {"vitest": "3.2.4"}})

VITEST_WORKSPACE_FILES = {
    "widget/package.json": VITEST_PACKAGE_JSON,
    "widget/src/price.ts": PRICE_SOURCE,
}

VITEST_CONFIG = "import { defineConfig } from 'vitest/config';\nexport default defineConfig({});\n"
VITE_CONFIG = "import { defineConfig } from 'vite';\nexport default defineConfig({});\n"


def stryker_config_in_workspace(tmp_path, files):
    """The config a fake Stryker receives for one batch over
    widget/src/price.ts lines 2-3 in a tree holding `files`,
    with the related tests given; returns the tree and the
    fake."""
    tree = write_tree(tmp_path / "tree", files)
    fake = FakeStryker()
    tools = StrykerTools(list_tests=lambda tree, path: [str(tree / "widget/test/checkout.spec.ts")], run=fake)
    run_stryker_batch(tree, "widget/src/price.ts", [(2, 3)], time.monotonic() + 60, tools=tools)
    return tree, fake


class TestStrykerInVitestWorkspace:
    @pytest.mark.parametrize("dependency_kind", ["dependencies", "devDependencies"])
    def test_runs_stryker_with_the_vitest_runner_options_instead_of_the_jest_ones_when_the_workspace_depends_on_vitest(
        self, tmp_path, dependency_kind,
    ):
        package_json = json.dumps({"scripts": {"test": "vitest run"}, dependency_kind: {"vitest": "3.2.4"}})
        files = {**VITEST_WORKSPACE_FILES, "widget/package.json": package_json}

        _, fake = stryker_config_in_workspace(tmp_path, files)
        assert fake.config is not None

        assert fake.config["testRunner"] == "vitest"
        assert "jest" not in fake.config
        assert isinstance(fake.config.get("vitest"), dict)

    def test_runs_stryker_with_the_vitest_runner_when_the_workspace_holds_a_vitest_config_but_no_vitest_dependency(
        self, tmp_path,
    ):
        files = {
            "widget/package.json": json.dumps({"scripts": {"test": "vitest run"}}),
            "widget/vitest.config.mts": VITEST_CONFIG,
            "widget/src/price.ts": PRICE_SOURCE,
        }

        _, fake = stryker_config_in_workspace(tmp_path, files)
        assert fake.config is not None

        assert fake.config["testRunner"] == "vitest"

    def test_runs_stryker_from_the_changed_files_vitest_workspace(self, tmp_path):
        tree, fake = stryker_config_in_workspace(tmp_path, VITEST_WORKSPACE_FILES)
        assert fake.cwd is not None

        assert Path(fake.cwd) == tree / "widget"

    def test_mutates_the_changed_ranges_by_their_vitest_workspace_relative_path(self, tmp_path):
        _, fake = stryker_config_in_workspace(tmp_path, VITEST_WORKSPACE_FILES)
        assert fake.config is not None

        assert fake.config["mutate"] == ["src/price.ts:2-3"]

    def test_points_the_vitest_runner_at_the_workspace_vitest_config_file(self, tmp_path):
        files = {**VITEST_WORKSPACE_FILES, "widget/vitest.config.mts": VITEST_CONFIG}

        _, fake = stryker_config_in_workspace(tmp_path, files)
        assert fake.config is not None

        assert fake.config.get("vitest", {}).get("configFile") == "vitest.config.mts"

    def test_points_the_vitest_runner_at_the_vitest_config_rather_than_the_vite_config_when_the_workspace_holds_both(
        self, tmp_path,
    ):
        files = {
            **VITEST_WORKSPACE_FILES, "widget/vite.config.ts": VITE_CONFIG, "widget/vitest.config.ts": VITEST_CONFIG,
        }

        _, fake = stryker_config_in_workspace(tmp_path, files)
        assert fake.config is not None

        assert fake.config.get("vitest", {}).get("configFile") == "vitest.config.ts"

    def test_points_the_vitest_runner_at_the_vite_config_when_the_workspace_holds_no_vitest_config(self, tmp_path):
        files = {**VITEST_WORKSPACE_FILES, "widget/vite.config.ts": VITE_CONFIG}

        _, fake = stryker_config_in_workspace(tmp_path, files)
        assert fake.config is not None

        assert fake.config.get("vitest", {}).get("configFile") == "vite.config.ts"

    def test_leaves_the_config_file_to_the_vitest_runner_default_when_the_workspace_holds_no_vitest_or_vite_config(
        self, tmp_path,
    ):
        _, fake = stryker_config_in_workspace(tmp_path, VITEST_WORKSPACE_FILES)
        assert fake.config is not None

        assert fake.config["testRunner"] == "vitest"
        assert "configFile" not in fake.config["vitest"]


class TestStrykerInWorkspaceWithJestAndVitest:
    @pytest.mark.parametrize("files", [
        pytest.param(
            {**VITEST_WORKSPACE_FILES, "widget/jest.config.js": "module.exports = {};\n"},
            id="jest config file beside a vitest dependency",
        ),
        pytest.param(
            {
                **VITEST_WORKSPACE_FILES,
                "widget/package.json": json.dumps({"devDependencies": {"jest": "29.7.0", "vitest": "3.2.4"}}),
            },
            id="jest and vitest both listed as dependencies",
        ),
        pytest.param(
            {
                **VITEST_WORKSPACE_FILES,
                "widget/jest.config.js": "module.exports = {};\n",
                "widget/vitest.config.ts": VITEST_CONFIG,
            },
            id="jest config file beside a vitest config file",
        ),
    ])
    def test_keeps_the_jest_runner_for_a_workspace_declaring_both_jest_and_vitest(self, tmp_path, files):
        _, fake = stryker_config_in_workspace(tmp_path, files)
        assert fake.config is not None

        assert fake.config["testRunner"] == "jest"
        assert "vitest" not in fake.config


# Stand in for the repo's installed jest and vitest: each logs
# its real cwd and arguments; jest lists the spec in
# JEST_LISTING_FILE.
#
# Vitest copies VITEST_LISTING_FILE, a jest-compatible JSON
# report, only to the path its --outputFile names and prints
# non-JSON progress to stdout.
#
# Vitest 5 writes no JSON report to stdout
# (https://vitest.dev/guide/migration) while --outputFile
# writes it on vitest 3, 4 and 5 (https://vitest.dev/guide/cli).
JEST_STUB_FOR_VITEST_TREE = """#!/bin/sh
{ pwd -P; printf '%s\\t' "$@"; echo; } >> "$JEST_CALLS_LOG"
cat "$JEST_LISTING_FILE"
"""

VITEST_LISTING_STUB = """#!/bin/sh
{ pwd -P; printf '%s\\t' "$@"; echo; } >> "$VITEST_CALLS_LOG"
output_file=
while [ $# -gt 0 ]; do
  case "$1" in
    --outputFile=*) output_file="${1#--outputFile=}" ;;
    --outputFile) if [ $# -gt 1 ]; then shift; output_file="$1"; fi ;;
  esac
  shift
done
echo " RUN  v5.1.2 $(pwd -P)"
if [ -n "$output_file" ]; then
  cat "$VITEST_LISTING_FILE" > "$output_file"
fi
exit 0
"""


def install_stub(tree, name, script):
    stub = tree / "node_modules/.bin" / name
    stub.parent.mkdir(parents=True, exist_ok=True)
    write_shell_stub(stub, script)


def vitest_listing(specs):
    return json.dumps({"testResults": [{"name": spec, "status": "passed"} for spec in specs]})


@pytest.fixture
def vitest_workspace_tree(tmp_path, monkeypatch):
    """A monorepo tree whose widget/ workspace runs vitest, with
    jest and vitest only in the repo's node_modules/.bin; jest,
    if asked, would list widget/test/legacy.spec.ts. Returns
    the tree, the jest and vitest calls logs, the vitest listing
    file and the real path of widget/test/checkout.spec.ts."""
    tree = write_tree(tmp_path / "tree", {
        **VITEST_WORKSPACE_FILES,
        "widget/test/checkout.spec.ts": "import '../src/price';\n",
        "widget/test/legacy.spec.ts": "import '../src/price';\n",
    })
    spec = os.path.realpath(tree / "widget/test/checkout.spec.ts")
    install_stub(tree, "jest", JEST_STUB_FOR_VITEST_TREE)
    install_stub(tree, "vitest", VITEST_LISTING_STUB)
    jest_calls, vitest_calls = tmp_path / "jest-calls.log", tmp_path / "vitest-calls.log"
    jest_listing, vitest_listing_file = tmp_path / "jest-listing.txt", tmp_path / "vitest-listing.json"
    jest_listing.write_text(f"{os.path.realpath(tree / 'widget/test/legacy.spec.ts')}\n")
    vitest_listing_file.write_text(vitest_listing([]))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setenv("JEST_CALLS_LOG", str(jest_calls))
    monkeypatch.setenv("JEST_LISTING_FILE", str(jest_listing))
    monkeypatch.setenv("VITEST_CALLS_LOG", str(vitest_calls))
    monkeypatch.setenv("VITEST_LISTING_FILE", str(vitest_listing_file))
    return SimpleNamespace(
        tree=tree, jest_calls=jest_calls, vitest_calls=vitest_calls, vitest_listing_file=vitest_listing_file, spec=spec,
    )


class TestRelatedTestsInVitestWorkspace:
    def test_never_runs_jest_to_list_the_related_tests_of_a_file_in_a_vitest_workspace(self, vitest_workspace_tree):
        related_tests(vitest_workspace_tree.tree, "widget/src/price.ts")

        assert not vitest_workspace_tree.jest_calls.exists()

    def test_asks_the_repo_vitest_from_the_changed_files_workspace_about_the_changed_file(self, vitest_workspace_tree):
        tree = vitest_workspace_tree.tree

        related_tests(tree, "widget/src/price.ts")

        assert vitest_workspace_tree.vitest_calls.exists(), "the repo vitest was never run"
        run_dir, arguments = vitest_workspace_tree.vitest_calls.read_text().splitlines()[:2]
        assert run_dir == os.path.realpath(tree / "widget")
        source = os.path.realpath(tree / "widget/src/price.ts")
        named_paths = [os.path.realpath(Path(run_dir) / argument) for argument in arguments.split("\t") if argument]
        assert source in named_paths

    def test_returns_the_spec_files_vitest_relates_to_the_changed_file(self, vitest_workspace_tree):
        vitest_workspace_tree.vitest_listing_file.write_text(vitest_listing([vitest_workspace_tree.spec]))

        assert related_tests(vitest_workspace_tree.tree, "widget/src/price.ts") == [vitest_workspace_tree.spec]

    def test_lists_no_related_test_and_never_starts_stryker_when_vitest_relates_no_spec_to_the_file(
        self, vitest_workspace_tree,
    ):
        def never_run(*arguments, **keywords):
            raise AssertionError("Stryker must not start")

        result = run_stryker_batch(
            vitest_workspace_tree.tree, "widget/src/price.ts", [(2, 3)], time.monotonic() + 60,
            tools=StrykerTools(run=never_run),
        )

        assert result is not None
        assert [(s["file"], s["line"], s["status"]) for s in result.survivors] == [
            ("widget/src/price.ts", 2, "no related test"),
        ]

    def test_starts_stryker_with_the_vitest_runner_when_vitest_relates_a_spec_to_the_file(self, vitest_workspace_tree):
        vitest_workspace_tree.vitest_listing_file.write_text(vitest_listing([vitest_workspace_tree.spec]))
        fake = FakeStryker()

        run_stryker_batch(
            vitest_workspace_tree.tree, "widget/src/price.ts", [(2, 3)], time.monotonic() + 60,
            tools=StrykerTools(run=fake),
        )

        assert fake.config is not None
        assert fake.config["testRunner"] == "vitest"


@pytest.fixture(params=["jest", "vitest"])
def discovery_workspace(request):
    if request.param == "jest":
        tree, calls_log, listing = request.getfixturevalue("workspace_tree")
        spec = tree / "core/test/checkout.spec.ts"
        listing.write_text(f"{spec}\n")
        return tree, "core/src/price.ts", calls_log, "jest", JEST_LISTING_STUB
    workspace = request.getfixturevalue("vitest_workspace_tree")
    workspace.vitest_listing_file.write_text(vitest_listing([workspace.spec]))
    return workspace.tree, "widget/src/price.ts", workspace.vitest_calls, "vitest", VITEST_LISTING_STUB


@pytest.fixture
def stalled_discovery(discovery_workspace, tmp_path, monkeypatch):
    tree, path, _, runner, listing_stub = discovery_workspace
    pid_file = tmp_path / "discovery-child.pid"
    monkeypatch.setenv("DISCOVERY_CHILD_PID", str(pid_file))
    stall = (
        '#!/bin/sh\n'
        'if [ "$1" = "--warm-up" ]; then exit 0; fi\n'
        'sleep 4 &\necho $! > "$DISCOVERY_CHILD_PID"\nwait\n'
    )
    install_stub(tree, runner, stall + listing_stub.split("\n", 1)[1])
    subprocess.run([tree / "node_modules/.bin" / runner, "--warm-up"], check=True)
    return tree, path, pid_file


class TestDiscoveryDeadline:
    def test_rejects_the_baseline_when_related_test_discovery_exceeds_the_deadline(self, stalled_discovery):
        tree, path, pid_file = stalled_discovery
        stryker = Mock(return_value=DeadlineResult(killed=False, returncode=0, stdout=""))
        started = time.monotonic()

        with pytest.raises(BaselineDeadlineExceeded):
            estimate_javascript_file(tree, path, [(2, 3)], started + 1, tools=StrykerTools(run=stryker))

        assert time.monotonic() - started < 3
        assert pid_file.exists(), "Discovery never started its child process"
        assert process_is_gone(int(pid_file.read_text()))
        stryker.assert_not_called()

    def test_skips_mutation_when_related_test_discovery_exceeds_the_deadline(self, stalled_discovery):
        tree, path, pid_file = stalled_discovery
        stryker = Mock(return_value=DeadlineResult(killed=False, returncode=0, stdout=""))
        started = time.monotonic()

        result = run_stryker_batch(tree, path, [(2, 3)], started + 1, tools=StrykerTools(run=stryker))

        assert result is None
        assert time.monotonic() - started < 3
        assert pid_file.exists(), "Discovery never started its child process"
        assert process_is_gone(int(pid_file.read_text()))
        stryker.assert_not_called()

    def test_does_not_start_related_test_discovery_when_the_baseline_budget_is_exhausted(self, discovery_workspace):
        tree, path, calls_log, _, _ = discovery_workspace
        stryker = Mock(return_value=DeadlineResult(killed=False, returncode=0, stdout=""))

        with pytest.raises(BaselineDeadlineExceeded):
            estimate_javascript_file(tree, path, [(2, 3)], time.monotonic() - 1, tools=StrykerTools(run=stryker))

        assert not calls_log.exists()
        stryker.assert_not_called()

    def test_does_not_start_related_test_discovery_when_the_mutation_budget_is_exhausted(self, discovery_workspace):
        tree, path, calls_log, _, _ = discovery_workspace
        stryker = Mock(return_value=DeadlineResult(killed=False, returncode=0, stdout=""))

        result = run_stryker_batch(tree, path, [(2, 3)], time.monotonic() - 1, tools=StrykerTools(run=stryker))

        assert result is None
        assert not calls_log.exists()
        stryker.assert_not_called()

    def test_does_not_launch_the_test_runner_when_scanning_spec_files_exhausts_the_deadline(
        self, discovery_workspace, monkeypatch,
    ):
        tree, path, calls_log, _, _ = discovery_workspace
        clock = SimpleNamespace(now=0.0)
        monkeypatch.setattr(mutation, "time", SimpleNamespace(monotonic=lambda: clock.now))
        scan_specs = mutation.specs_by_stem

        def scan_until_deadline(*args, **kwargs):
            specs = scan_specs(*args, **kwargs)
            clock.now = 10.0
            return specs

        monkeypatch.setattr(mutation, "specs_by_stem", scan_until_deadline)
        stryker = Mock()

        result = run_stryker_batch(tree, path, [(2, 3)], 10.0, tools=StrykerTools(run=stryker))

        assert result is None
        assert not calls_log.exists()
        stryker.assert_not_called()

    def test_rejects_the_baseline_when_discovery_returns_after_the_deadline(self, tmp_path, monkeypatch):
        clock = SimpleNamespace(now=0.0)
        monkeypatch.setattr(mutation, "time", SimpleNamespace(monotonic=lambda: clock.now))
        stryker = Mock()

        def list_tests(tree, path):
            clock.now = 11.0
            return [str(tree / "src/price.test.js")]

        with pytest.raises(BaselineDeadlineExceeded, match="Related test discovery"):
            estimate_javascript_file(
                tmp_path, "src/price.js", [(2, 3)], 10.0, tools=StrykerTools(list_tests=list_tests, run=stryker),
            )

        stryker.assert_not_called()

    @pytest.mark.parametrize("operation", [estimate_javascript_file, run_stryker_batch])
    def test_propagates_discovery_failures_other_than_deadline_expiry(self, discovery_workspace, operation):
        tree, path, _, runner, _ = discovery_workspace
        install_stub(tree, runner, '#!/bin/sh\necho "broken test configuration" >&2\nexit 1\n')
        stryker = Mock()

        with pytest.raises(ToolError, match="broken test configuration"):
            operation(tree, path, [(2, 3)], time.monotonic() + 60, tools=StrykerTools(run=stryker))

        stryker.assert_not_called()


NODE_TOOLS_PACKAGE_JSON = SCRIPTS_DIR / "quality_metrics/node_tools/package.json"


class TestPinnedStrykerRunners:
    def test_pins_the_stryker_vitest_runner_at_the_stryker_core_version(self):
        dependencies = json.loads(NODE_TOOLS_PACKAGE_JSON.read_text())["dependencies"]

        assert dependencies.get("@stryker-mutator/vitest-runner") == dependencies["@stryker-mutator/core"]


class TestStrykerJestConfigOverride:
    def test_rounds_a_positive_subminute_budget_to_one_minute(self, tmp_path):
        config = stryker_config(
            path="src/price.js", ranges=[(2, 3)],
            jest_options=jest_runner_options(tests=["/repo/src/price.test.js"], config_file="jest.config.js"),
            report_path=tmp_path / "r.json", minutes_left=0.25,
        )

        assert config["dryRunTimeoutMinutes"] == 1

    def test_uses_strykers_intrinsic_dry_run_timeout_without_a_phase_budget(self, tmp_path):
        try:
            config = stryker_config(
                path="src/price.js", ranges=[(2, 3)],
                jest_options=jest_runner_options(tests=["/repo/src/price.test.js"], config_file="jest.config.js"),
                report_path=tmp_path / "r.json", minutes_left=float("inf"),
            )
        except OverflowError as error:
            config = error

        assert isinstance(config, dict), f"Expected Stryker configuration, got {config!r}"
        assert "dryRunTimeoutMinutes" not in config

    # jest 29 refuses testMatch beside a configured testRegex
    # ("cannot be used together", jest-config's
    # build/normalize.js), and a monorepo root config often
    # sets testRegex.
    def test_pins_jest_to_exactly_the_related_tests_by_path_regex_with_test_match_cleared(self):
        options = jest_runner_options(tests=["/repo/src/price [v2].test.js"], config_file="jest.config.js")

        override = options["config"]
        [pattern] = override["testRegex"]
        assert override["testMatch"] is None
        assert re.search(pattern, "/repo/src/price [v2].test.js")
        assert not re.search(pattern, "/repo/src/price [v2].test.jsx")
        assert not re.search(pattern, "/other/repo/src/price [v2].test.js")

    # jest 29 runs tests in a worker whenever the config sets
    # workerIdleMemoryLimit, --runInBand or not (@jest/core's
    # build/testSchedulerHelper.js), and Stryker reads its
    # per-test coverage only from tests run in its own process.
    def test_clears_the_worker_memory_limit_so_jest_runs_the_tests_inside_the_stryker_process(self):
        options = jest_runner_options(tests=["/repo/src/price.test.js"], config_file="jest.config.js")

        assert "workerIdleMemoryLimit" in options["config"]
        assert options["config"]["workerIdleMemoryLimit"] is None

    # Stryker's sandbox copies only its cwd, so a workspace
    # config doing require('../jest.config') breaks there.
    def test_mutates_the_checked_tree_in_place_so_a_config_requiring_a_file_above_the_workspace_resolves(self, tmp_path):
        config = stryker_config(
            path="src/price.js", ranges=[(2, 3)],
            jest_options=jest_runner_options(tests=["/repo/src/price.test.js"], config_file="jest.config.js"),
            report_path=tmp_path / "r.json", minutes_left=4.2,
        )

        assert config["inPlace"] is True

    # Stryker aborts its dry run when jest runs no test, as for
    # a type-only file the related tests import only for types.
    def test_lets_stryker_finish_a_batch_whose_related_tests_run_nothing(self, tmp_path):
        config = stryker_config(
            path="src/types.ts", ranges=[(1, 40)],
            jest_options=jest_runner_options(tests=["/repo/src/types.test.ts"], config_file="jest.config.js"),
            report_path=tmp_path / "r.json", minutes_left=4.2,
        )

        assert config["allowEmpty"] is True


def crashing_batch(failing_paths, message):
    """A batch runner whose real Stryker batch fails on
    `failing_paths` with `message` and finishes the others."""

    def list_tests(tree, path):
        if path in failing_paths:
            raise ToolError(message)
        return []

    return lambda tree, path, ranges, deadline: run_stryker_batch(
        tree, path, ranges, deadline, tools=StrykerTools(list_tests=list_tests),
    )


STRYKER_STDOUT = (
    "\x1b[32m11:05:27 (33234) INFO ProjectReader\x1b[39m Found 1 of 4 file(s) to be mutated.\n"
    "\x1b[91m11:05:27 (33234) ERROR Stryker\x1b[39m Unexpected error occurred while running "
    "Stryker StrykerError: Error: Could not inject [class JestWrapper]. Cause: Cannot find module 'jest'\n"
    "Require stack:\n"
)


def ask_for_failed_run(stdout, stderr):
    """The ask raised by a Stryker run that exits 1."""
    failed = Mock(return_value=DeadlineResult(killed=False, returncode=1, stdout=stdout, stderr=stderr))
    tools = StrykerTools(list_tests=lambda tree, path: ["/t.test.js"], run=failed)
    result = measure_javascript_mutation(
        Path("/tree"), {"a.js": [(3, 4)]}, time.monotonic() + 60,
        run_batch=lambda tree, path, ranges, deadline: run_stryker_batch(
            tree, path, ranges, deadline, tools=tools,
        ),
    )
    [ask] = result["asks"]
    return ask


class TestStrykerCannotRun:
    def test_gives_a_failed_file_one_flagged_pessimistic_record_and_still_runs_the_others(self):
        changed = {"a.js": [(3, 4)], "b.js": [(7, 9)]}
        run_batch = crashing_batch({"a.js"}, "jest --listTests failed on a.js: boom")

        result = measure_javascript_mutation(
            Path("/tree"), changed, time.monotonic() + 60, run_batch=run_batch,
        )

        by_file = {item["file"]: item for item in result["surviving_mutants"]}
        assert by_file["a.js"] == {
            "file": "a.js", "line": 3, "metric": "mutation", "value": 1, "limit": 0,
            "scope": "file", "mutator": None, "replacement": None,
            "status": "stryker could not run", "pessimistic": True, "label": DEFERRED_LABEL,
        }
        assert by_file["b.js"]["status"] == "no related test"
        assert result["mutation_summary"]["survived"] == 2

    def test_gives_the_run_one_ask_naming_stryker_and_every_failed_path(self):
        changed = {"a.js": [(3, 4)], "b.js": [(7, 9)]}
        run_batch = crashing_batch({"a.js", "b.js"}, "Stryker failed on x: boom")

        result = measure_javascript_mutation(
            Path("/tree"), changed, time.monotonic() + 60, run_batch=run_batch,
        )

        [ask] = result["asks"]
        assert (ask["tool"], ask["metric"], ask["choices"]) == ("stryker", "mutation", ["fix now", "defer"])
        assert sorted(ask["failed_paths"]) == ["a.js", "b.js"]
        assert "boom" in ask["reason"]

    def test_gives_no_ask_when_every_file_ran(self):
        run_batch = crashing_batch(set(), "unused")

        result = measure_javascript_mutation(
            Path("/tree"), {"a.js": [(1, 2)]}, time.monotonic() + 60, run_batch=run_batch,
        )

        assert result["asks"] == []

    def test_quotes_the_stryker_error_line_from_stdout_when_stderr_opens_with_noise(self):
        ask = ask_for_failed_run(
            stdout=STRYKER_STDOUT, stderr="node:internal/process/promises:394\n    triggerUncaughtException()\n",
        )

        assert "Cannot find module 'jest'" in ask["reason"]
        assert "\x1b" not in ask["reason"]
        assert "\n" not in ask["reason"]

    def test_quotes_the_stryker_error_when_stderr_is_empty(self):
        ask = ask_for_failed_run(stdout=STRYKER_STDOUT, stderr="")

        assert "Cannot find module 'jest'" in ask["reason"]


class TestCannotRunAsk:
    def test_prefers_the_first_error_level_line_over_the_first_line(self):
        message = (
            "\x1b[32m11:05:27 (1) INFO Stryker\x1b[39m starting\n"
            "\x1b[91m11:05:27 (1) ERROR Stryker\x1b[39m it broke\nmore"
        )

        reason = cannot_run_ask("stryker", ["a.js"], message)["reason"]

        assert reason == "stryker could not run on 1 file: 11:05:27 (1) ERROR Stryker it broke"

    def test_falls_back_to_the_first_non_empty_line_without_an_error_level(self):
        reason = cannot_run_ask("mutmut", ["a.py"], "\n\nboom\nlater")["reason"]

        assert reason == "mutmut could not run on 1 file: boom"

    def test_quotes_the_final_exception_of_a_chained_traceback_printed_after_progress_output(self):
        message = (
            "Generating mutants\n"
            "Traceback (most recent call last):\n"
            '  File "/tools/mutmut/__main__.py", line 1022, in run\n'
            "    stats = load_stats()\n"
            "KeyError: 'mutants'\n"
            "\n"
            "During handling of the above exception, another exception occurred:\n"
            "\n"
            "Traceback (most recent call last):\n"
            '  File "/tools/mutmut/__main__.py", line 1030, in run\n'
            "    raise FileNotFoundError(path)\n"
            "FileNotFoundError: mutants/src/cart.py\n"
        )

        reason = cannot_run_ask("mutmut", ["src/cart.py"], message)["reason"]

        assert reason == "mutmut could not run on 1 file: FileNotFoundError: mutants/src/cart.py"

    def test_quotes_the_exception_pytest_marks_rather_than_its_error_collecting_banner(self):
        message = (
            "    done in 59ms (2 files mutated, 0 ignored, 0 unmodified)\n"
            "==================================== ERRORS ====================================\n"
            "_____________________ ERROR collecting tests/test_price.py _____________________\n"
            "ImportError while importing test module '/tmp/tree/mutants/tests/test_price.py'.\n"
            "Hint: make sure your test modules/packages have valid Python names.\n"
            "Traceback:\n"
            "tests/test_price.py:1: in <module>\n"
            "    import not_a_real_module\n"
            "E   ModuleNotFoundError: No module named 'not_a_real_module'\n"
            "=========================== short test summary info ============================\n"
            "ERROR tests/test_price.py\n"
            "failed to collect stats. runner returned 2\n"
        )

        reason = cannot_run_ask("mutmut", ["pkg/price.py"], message)["reason"]

        assert reason == "mutmut could not run on 1 file: ModuleNotFoundError: No module named 'not_a_real_module'"

    # mutmut runs pytest with `--tb=native`, so a setup error
    # prints a plain traceback with no `E` line under a banner
    # that carries the word ERROR.
    def test_quotes_the_exception_of_a_pytest_setup_error_rather_than_its_error_at_setup_banner(self):
        message = (
            "==================================== ERRORS ====================================\n"
            "__________ ERROR at setup of TestDottedTestFile.test_reads_the_config __________\n"
            "[gw0] darwin -- Python 3.15.2 /tmp/uv/bin/python\n"
            "Traceback (most recent call last):\n"
            '  File "/tmp/uv/site-packages/_pytest/runner.py", line 361, in from_call\n'
            "    result: TResult | None = func()\n"
            '  File "/tmp/tree/tests/test_setup.py", line 6, in config_file\n'
            '    return open(tmp_path / "mutants" / "conftest.py")\n'
            "FileNotFoundError: [Errno 2] No such file or directory: '/tmp/tree/mutants/conftest.py'\n"
            "=========================== short test summary info ============================\n"
            "ERROR tests/test_setup.py::TestDottedTestFile::test_reads_the_config - FileNo...\n"
            "1 error in 0.36s\n"
            "failed to collect stats. runner returned 1\n"
        )

        reason = cannot_run_ask("mutmut", ["pkg/price.py"], message)["reason"]

        assert reason == (
            "mutmut could not run on 1 file: "
            "FileNotFoundError: [Errno 2] No such file or directory: '/tmp/tree/mutants/conftest.py'"
        )

    def test_names_the_file_count_but_no_file_path_when_many_files_cannot_run(self):
        paths = [f"configs/ai-docs/agents-cli/hooks/check-hook-{index:02d}.py" for index in range(1, 62)]

        reason = cannot_run_ask("mutmut", paths, "Traceback (most recent call last):\n  File x")["reason"]

        assert reason == "mutmut could not run on 61 files: Traceback (most recent call last):"

    def test_keeps_every_file_it_could_not_run_on_in_the_ask(self):
        paths = ["configs/ai-docs/agents-cli/hooks/check-new-en-and-em-dashes.py", "configs/ai-docs/agents-cli/hooks/check-git-commands.py"]

        assert cannot_run_ask("mutmut", paths, "boom")["failed_paths"] == paths

    def test_says_no_output_for_an_empty_message(self):
        assert cannot_run_ask("mutmut", ["a.py"], "")["reason"].endswith(": no output")


def estimates_by_path(estimates):
    """An estimator handing each path its `(test seconds,
    mutants)` from `estimates`."""
    def estimate(tree, path, ranges, deadline):
        test_seconds, mutants = estimates[path]
        return MutationEstimate(
            test_seconds=test_seconds, mutants=mutants,
            mutant_source="stryker dry run", test_time_source=TEST_TIME_SOURCE,
        )

    return estimate


def recording_batch(calls):
    def run_batch(tree, path, ranges, deadline):
        calls.append(path)
        return BatchResult(killed=3, survivors=[])

    return run_batch


class TestMutationBudget:
    def test_expired_budget_records_every_changed_file_with_a_reason(self):
        changed = {"a.ts": [(4, 5), (11, 13)], "b.ts": [(8, 9)]}

        result = expired_budget_split(changed)

        assert result.fitting == {}
        assert result.records == []
        assert result.skipped == [
            {"file": "a.ts", "lines": "4-5", "label": NO_TIME_TO_ESTIMATE},
            {"file": "a.ts", "lines": "11-13", "label": NO_TIME_TO_ESTIMATE},
            {"file": "b.ts", "lines": "8-9", "label": NO_TIME_TO_ESTIMATE},
        ]

    @pytest.mark.parametrize(("seconds", "fits"), [(3.0, True), (4.0, False)])
    def test_honors_explicit_budget_and_admits_an_estimate_at_its_boundary(self, monkeypatch, seconds, fits):
        monkeypatch.setattr(mutation_budget, "time", SimpleNamespace(monotonic=lambda: 0.0))
        changed = {"src/cart.ts": [(4, 5)]}
        budget = MutationBudget(3, estimates_by_path({"src/cart.ts": (seconds, 1)}))

        result = split_by_budget(Path("/tree"), changed, 100, budget, "tool unavailable")

        assert result.fitting == (changed if fits else {})
        assert result.estimates[0]["ran"] is fits

    @pytest.mark.parametrize("expires_during_estimate", [False, True])
    def test_budget_exhaustion_keeps_a_skip_record_for_each_changed_file(self, monkeypatch, expires_during_estimate):
        monkeypatch.setattr(mutation_budget, "time", SimpleNamespace(monotonic=lambda: 0.0))
        estimate = Mock(side_effect=BaselineDeadlineExceeded("timing expired"))
        changed = {"a.ts": [(4, 5)], "b.ts": [(8, 9)]}
        seconds = 3 if expires_during_estimate else 0

        result = split_by_budget(Path("/tree"), changed, 100, MutationBudget(seconds, estimate), "tool unavailable")

        status = "mutation: not run, budget expired while timing the related tests" if expires_during_estimate else NO_TIME_TO_ESTIMATE
        assert result.records == []
        assert result.skipped == [
            {"file": "a.ts", "lines": "4-5", "label": status},
            {"file": "b.ts", "lines": "8-9", "label": status},
        ]
        assert result.fitting == {}

    def test_reports_exhausted_budget_when_the_stryker_baseline_times_out(self, tmp_path):
        path = "core/src/discount.ts"
        tree = write_tree(tmp_path / "tree", {**WORKSPACE_FILES, path: ESTIMATED_SOURCE})
        tools = StrykerTools(
            list_tests=lambda tree, path: [str(tree / "core/test/discount.spec.ts")],
            run=FakeStrykerDryRun("", returncode=None, killed=True),
        )
        calls = []
        result = measure_javascript_mutation(
            tree, {path: [(2, 4)]}, time.monotonic() + 300,
            run_batch=recording_batch(calls),
            budget=MutationBudget(300, partial(estimate_javascript_file, tools=tools)),
        )

        assert calls == []
        assert result["surviving_mutants"] == []
        assert result["mutants_not_run"] == [{
            "file": path, "lines": "2-4", "label": "mutation: not run, budget expired while timing the related tests",
        }]
        assert result["mutation_summary"] == {"killed": 0, "survived": 0, "not_run_ranges": 1}
        assert result["asks"] == []

    def test_runs_the_stryker_batch_when_the_estimate_fits_the_budget(self):
        calls = []

        measure_javascript_mutation(
            Path("/tree"), {"src/cart.ts": [(4, 9)]}, time.monotonic() + 300,
            run_batch=recording_batch(calls),
            budget=MutationBudget(300, estimates_by_path({"src/cart.ts": (2.5, 40)})),
        )

        assert calls == ["src/cart.ts"]

    def test_records_the_formula_and_both_inputs_of_the_estimate_of_a_file_that_ran(self):
        result = measure_javascript_mutation(
            Path("/tree"), {"src/cart.ts": [(4, 9)]}, time.monotonic() + 300,
            run_batch=recording_batch([]),
            budget=MutationBudget(300, estimates_by_path({"src/cart.ts": (2.5, 40)})),
        )

        assert result["mutation_estimates"] == [{
            "file": "src/cart.ts", "test_seconds": 2.5, "test_time_source": TEST_TIME_SOURCE,
            "mutants": 40, "mutant_source": "stryker dry run", "formula": ESTIMATE_FORMULA,
            "estimate_seconds": 100.0, "budget_seconds": 300, "ran": True,
        }]

    def test_runs_no_stryker_batch_when_the_estimate_exceeds_the_budget(self):
        calls = []

        measure_javascript_mutation(
            Path("/tree"), {"src/cart.ts": [(4, 9)]}, time.monotonic() + 300,
            run_batch=recording_batch(calls),
            budget=MutationBudget(300, estimates_by_path({"src/cart.ts": (4.2, 120)})),
        )

        assert calls == []

    def test_runs_a_stryker_batch_estimated_over_five_minutes_when_no_budget_is_set(self):
        calls = []

        try:
            result = measure_javascript_mutation(
                Path("/tree"), {"src/cart.ts": [(4, 9)]}, float("inf"),
                run_batch=recording_batch(calls),
                budget=MutationBudget(None, estimates_by_path({"src/cart.ts": (4.2, 120)})),
            )
        except TypeError as error:
            result = error

        assert isinstance(result, dict), f"Expected Stryker mutation results, got {result!r}"
        assert calls == ["src/cart.ts"]
        assert result["mutation_summary"] == {"killed": 3, "survived": 0, "not_run_ranges": 0}
        [estimate] = result["mutation_estimates"]
        assert (estimate["budget_seconds"], estimate["estimate_seconds"], estimate["ran"]) == (None, 504.0, True)

    def test_records_skipped_ranges_quoting_the_estimate_when_it_exceeds_the_budget(self):
        result = measure_javascript_mutation(
            Path("/tree"), {"src/cart.ts": [(4, 9), (12, 13)]}, time.monotonic() + 300,
            run_batch=recording_batch([]),
            budget=MutationBudget(300, estimates_by_path({"src/cart.ts": (4.2, 120)})),
        )

        label = "mutation: not run, estimate 8.4 min (test time 4.2 s x 120 mutants)"
        assert result["surviving_mutants"] == []
        assert result["mutants_not_run"] == [
            {"file": "src/cart.ts", "lines": "4-9", "label": label},
            {"file": "src/cart.ts", "lines": "12-13", "label": label},
        ]
        assert result["mutation_summary"] == {"killed": 0, "survived": 0, "not_run_ranges": 2}

    def test_runs_files_in_order_until_their_summed_estimates_no_longer_fit_the_budget(self):
        calls = []
        estimate = estimates_by_path({"a.ts": (2.0, 50), "b.ts": (2.0, 50), "c.ts": (3.0, 50)})

        result = measure_javascript_mutation(
            Path("/tree"), {"c.ts": [(1, 2)], "b.ts": [(1, 2)], "a.ts": [(1, 2)]}, time.monotonic() + 300,
            run_batch=recording_batch(calls), budget=MutationBudget(300, estimate),
        )

        assert calls == ["a.ts", "b.ts"]
        assert result["surviving_mutants"] == []
        assert [item["file"] for item in result["mutants_not_run"]] == ["c.ts"]
        assert result["mutation_summary"] == {"killed": 6, "survived": 0, "not_run_ranges": 1}

    def test_fails_the_file_and_asks_for_stryker_when_the_estimate_cannot_start_stryker(self):
        calls = []

        def missing_stryker(tree, path, ranges, deadline):
            raise ToolError("'stryker' is not installed; run install.sh")

        result = measure_javascript_mutation(
            Path("/tree"), {"src/cart.ts": [(4, 9)]}, time.monotonic() + 300,
            run_batch=recording_batch(calls), budget=MutationBudget(300, missing_stryker),
        )

        [record] = result["surviving_mutants"]
        assert (calls, record["status"], record["pessimistic"]) == ([], "stryker could not run", True)
        [ask] = result["asks"]
        assert (ask["tool"], ask["failed_paths"]) == ("stryker", ["src/cart.ts"])
        assert "not installed" in ask["reason"]


ESTIMATED_SOURCE = """export function discount(total: number): number {
  // ten off a big total

  return total > 100 ? total - 10 : total;
}
"""

INSTRUMENTED_LOG = (
    "12:00:01 (4242) INFO ProjectReader Found 1 of 3 file(s) to be mutated.\n"
    "12:00:02 (4242) INFO Instrumenter Instrumented 1 source file(s) with 14 mutant(s)\n"
    "12:00:05 (4242) INFO DryRunExecutor Initial test run succeeded. Ran 2 tests in 3 seconds.\n"
)


class FakeStrykerDryRun:
    """Stands in for `run_until` running Stryker's dry run:
    keeps the config it was given and prints `stdout`."""

    def __init__(self, stdout, returncode: int | None = 0, *, killed=False):
        self.config = None
        self.result = DeadlineResult(killed=killed, returncode=returncode, stdout=stdout)

    def __call__(self, command, deadline, cwd, env):
        self.config = json.loads(Path(command[2]).read_text())
        return self.result


@pytest.fixture
def estimate_in_workspace(tmp_path):
    """Estimates core/src/discount.ts lines 2-4 with a fake
    Stryker printing `stdout`, under a clock reading 10.0 s
    then 13.5 s; returns the fake and the estimate."""
    def run(stdout, returncode: int | None = 0, *, killed=False):
        tree = write_tree(tmp_path / "tree", {**WORKSPACE_FILES, "core/src/discount.ts": ESTIMATED_SOURCE})
        fake = FakeStrykerDryRun(stdout, returncode, killed=killed)
        readings = iter([10.0, 13.5])
        tools = StrykerTools(
            list_tests=lambda tree, path: [str(tree / "core/test/discount.spec.ts")], run=fake,
            clock=lambda: next(readings),
        )
        estimate = estimate_javascript_file(tree, "core/src/discount.ts", [(2, 4)], time.monotonic() + 60, tools=tools)
        return fake, estimate

    return run


class TestStrykerEstimate:
    def test_estimates_zero_mutants_and_test_time_when_no_tests_reach_the_file(self, tmp_path):
        stryker = Mock()

        estimate = estimate_javascript_file(
            tmp_path, "src/orphan.js", [(2, 3)], time.monotonic() + 60,
            tools=StrykerTools(list_tests=lambda tree, path: [], run=stryker),
        )

        assert estimate == MutationEstimate(
            test_seconds=0.0, mutants=0, mutant_source="no related test", test_time_source=TEST_TIME_SOURCE,
        )
        stryker.assert_not_called()

    def test_rejects_the_baseline_without_launching_stryker_when_the_deadline_expires_before_launch(
        self, tmp_path, monkeypatch,
    ):
        clock = SimpleNamespace(now=0.0)
        monkeypatch.setattr(mutation, "time", SimpleNamespace(monotonic=lambda: clock.now))
        stryker = Mock()

        def before_dry_run():
            clock.now = 10.0
            return clock.now

        with pytest.raises(BaselineDeadlineExceeded, match="Stryker dry run"):
            estimate_javascript_file(
                tmp_path, "src/price.js", [(2, 3)], 10.0,
                tools=StrykerTools(
                    list_tests=lambda tree, path: [str(tree / "src/price.test.js")], run=stryker, clock=before_dry_run,
                ),
            )

        stryker.assert_not_called()

    def test_runs_stryker_as_a_dry_run_that_mutates_only_the_changed_lines(self, estimate_in_workspace):
        fake, _ = estimate_in_workspace(INSTRUMENTED_LOG)

        assert (fake.config["dryRunOnly"], fake.config["mutate"]) == (True, ["src/discount.ts:2-4"])

    def test_takes_the_test_time_from_the_wall_time_of_the_dry_run(self, estimate_in_workspace):
        _, estimate = estimate_in_workspace(INSTRUMENTED_LOG)

        assert estimate.test_seconds == 3.5

    def test_counts_the_mutants_stryker_instruments_on_the_changed_lines(self, estimate_in_workspace):
        _, estimate = estimate_in_workspace(INSTRUMENTED_LOG)

        assert (estimate.mutants, estimate.mutant_source) == (14, "stryker dry run")

    def test_falls_back_to_changed_executable_lines_times_the_assumed_mutants_per_line_when_stryker_prints_no_count(
        self, estimate_in_workspace,
    ):
        _, estimate = estimate_in_workspace("12:00:05 (4242) INFO DryRunExecutor Initial test run succeeded.\n")

        assert estimate.mutants == 1 * ASSUMED_MUTANTS_PER_LINE
        assert estimate.mutant_source == (
            f"estimated as 1 changed executable lines x {ASSUMED_MUTANTS_PER_LINE} mutants per line "
            "(assumed: no documented per-line count): Stryker printed no mutant count"
        )

    def test_raises_a_tool_error_quoting_stryker_when_the_dry_run_fails(self, estimate_in_workspace):
        with pytest.raises(ToolError, match="Initial test run failed"):
            estimate_in_workspace("12:00:05 (4242) ERROR DryRunExecutor Initial test run failed.\n", returncode=1)

    def test_rejects_the_baseline_when_the_dry_run_hits_the_deadline(self, estimate_in_workspace):
        partial_output = "12:00:02 (4242) INFO Instrumenter Instrumented 1 source file(s) with 14 mutant(s)\n"

        with pytest.raises(ToolError, match=r"core/src/discount\.ts.*deadline"):
            estimate_in_workspace(partial_output, returncode=None, killed=True)
