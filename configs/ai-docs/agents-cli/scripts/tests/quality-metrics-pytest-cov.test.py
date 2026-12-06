import subprocess
import sys
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    CART_LCOV,
    SCRIPTS_DIR,
    assert_fell_through_to_global,
    coverage_records_of,
    coverage_run_for,
    generous_policy,
    headroom_policy,
    install_global_collector,
    install_repo_tool_that_always_times_out,
    install_stub_tool,
    make_repo,
)

sys.path.insert(0, str(SCRIPTS_DIR))

import pytest

from quality_metrics import sourcing
from quality_metrics.touched import Target

# `source = .` makes coverage list a module no test imports.
BASE_COVERAGE_CONFIG = "[run]\nsource = .\n"
BRANCH_COVERAGE_CONFIG = "[run]\nsource = .\nomit = legacy.py\n"

# 3 of 4 coverable lines run: the test calls total, not
# refund.
CART_MODULE = (
    "def total(price, quantity):\n"
    "    return price * quantity\n"
    "\n"
    "\n"
    "def refund(price):\n"
    "    return -price\n"
)
CART_TEST = "from cart import total\n\n\ndef test_total():\n    assert total(10, 3) == 30\n"
LEGACY_MODULE = "def archive(order):\n    return order\n"
PYTEST_COV_REPO_FILES = {
    ".coveragerc": BASE_COVERAGE_CONFIG,
    "cart.py": CART_MODULE,
    "legacy.py": LEGACY_MODULE,
    "test_cart.py": CART_TEST,
}
MEASURED_CART_PERCENT = 75

GLOBAL_HITS = {"cart.py": {1: 1, 2: 1}}
GLOBAL_COVERAGE_PY_SOURCE = {"kind": "global", "tool": "coverage.py"}
PYTEST_COV_SOURCE = {"kind": "repo", "tool": "pytest-cov"}

# The stubs below stand in for the `uv run ... pytest` command.
PYTEST_NO_REPORT_STUB = """#!/bin/bash
echo attempt >> "$ATTEMPT_LOG"
exit 0
"""

# pytest exits 5 when it collected no tests.
PYTEST_NO_TESTS_STUB = """#!/bin/bash
echo attempt >> "$ATTEMPT_LOG"
echo "no tests ran in 0.01s" >&2
exit 5
"""

# Copies the lcov fixture to the report path it is given.
WRITE_LCOV_FROM_FIXTURE = """#!/bin/bash
for argument in "$@"; do
  case "$argument" in
    --cov-report=lcov:*) report="${argument#--cov-report=lcov:}";;
  esac
done
cp "$LCOV_FIXTURE" "$report"
"""

# Writes the report, then misses the repo's own threshold in
# pytest-cov's words.
PYTEST_COV_THRESHOLD_STUB = WRITE_LCOV_FROM_FIXTURE + """echo "FAIL Required test coverage of 95% not reached. Total coverage: 92.00%" >&2
exit 1
"""

# pytest's own summary line for a run with failing tests.
PYTEST_FAILED_TESTS_STUB = """#!/bin/bash
echo "=========== 2 failed, 10 passed in 0.31s ===========" >&2
exit 1
"""

# pytest dying on an internal error: a trace, no report.
PYTEST_CRASH_STUB = """#!/bin/bash
echo attempt >> "$ATTEMPT_LOG"
echo "INTERNALERROR> Traceback (most recent call last):" >&2
echo "INTERNALERROR> KeyError: 'rootdir'" >&2
exit 3
"""

FallThroughCase = namedtuple("FallThroughCase", "stub exit_class candidate attempts")

FALL_THROUGH_CASES = [
    FallThroughCase(PYTEST_NO_REPORT_STUB, "no_coverage_data", "repo pytest-cov wrote no coverage data", 1),
    FallThroughCase(PYTEST_CRASH_STUB, "crash", "repo pytest-cov crashed", 1),
]
FALL_THROUGH_IDS = ["no-coverage-report-written", "internal-error"]


def cart_target(repo):
    return Target(repo / "cart.py", "python", None, repo_path="cart.py")


def install_stub_pytest_cov(tmp_path, monkeypatch, stub):
    lcov_fixture = tmp_path / "cart.lcov"
    lcov_fixture.write_text(CART_LCOV.replace("SF:src/cart.js", "SF:cart.py"))
    monkeypatch.setenv("LCOV_FIXTURE", str(lcov_fixture))
    monkeypatch.setenv("ATTEMPT_LOG", str(tmp_path / "attempts.log"))
    install_stub_tool(tmp_path, monkeypatch, "uv", stub)


def measure_cart_with_stub(tmp_path, monkeypatch, stub, **options):
    """The coverage run, its records and the global collector's
    calls for cart.py."""
    repo = make_repo(tmp_path, PYTEST_COV_REPO_FILES)
    install_stub_pytest_cov(tmp_path, monkeypatch, stub)
    global_calls = []
    install_global_collector(monkeypatch, global_calls, GLOBAL_HITS)
    options.setdefault("policy", generous_policy())
    coverage_run = coverage_run_for(repo, tmp_path, **options)
    records = coverage_records_of(tmp_path, cart_target(repo), coverage_run)
    return coverage_run, records, global_calls


def test_should_measure_python_coverage_with_the_repo_pytest_cov_and_name_it_as_the_source_when_the_tool_map_lists_pytest_cov(
    tmp_path, monkeypatch
):
    repo = make_repo(tmp_path, PYTEST_COV_REPO_FILES)
    global_calls = []
    install_global_collector(monkeypatch, global_calls, GLOBAL_HITS)
    coverage_run = coverage_run_for(repo, tmp_path, policy=generous_policy())

    records = coverage_records_of(tmp_path, cart_target(repo), coverage_run)

    (source,) = coverage_run.sources
    assert source["source"] == PYTEST_COV_SOURCE
    assert source["side_pr_candidate"] is None
    assert [record["value"] for record in records] == [MEASURED_CART_PERCENT]
    assert global_calls == []


def test_should_measure_with_the_base_ref_coverage_config_when_the_branch_omits_an_uncovered_file(tmp_path):
    repo = make_repo(tmp_path, PYTEST_COV_REPO_FILES)
    (repo / ".coveragerc").write_text(BRANCH_COVERAGE_CONFIG)

    run = sourcing.run_repo_pytest_cov(repo, base_ref="HEAD")

    assert run["hits_by_file"]["legacy.py"] == {1: 0, 2: 0}
    assert run["hits_by_file"]["cart.py"] == {1: 1, 2: 1, 5: 1, 6: 0}


# A caller measuring itself in parallel mode, the way
# python_coverage.collect_python sets up its own pytest run.
CALLER_PARALLEL_COVERAGE_CONFIG = "[run]\nparallel = True\n"
CALLER_DATA_FILE_SUFFIX = "callerhost.4242.Xabc123"
WRITE_REAL_COVERAGE_DATA = (
    "import sys, coverage\n"
    "data = coverage.CoverageData(sys.argv[1])\n"
    "data.add_lines({sys.argv[2]: [1, 2]})\n"
    "data.write()\n"
)


def write_caller_coverage_data(caller_dir):
    """A real coverage.py data file, named the way a parallel
    run names its per-process file."""
    data_file = caller_dir / f".coverage.{CALLER_DATA_FILE_SUFFIX}"
    subprocess.run(
        ["uv", "run", "--no-project", "--with", "coverage", "--", "python", "-c",
         WRITE_REAL_COVERAGE_DATA, str(data_file), str(caller_dir / "caller.py")],
        check=True, capture_output=True,
    )
    return data_file


def test_should_leave_a_callers_coverage_data_files_untouched_when_running_the_repos_own_pytest_cov(
    tmp_path, monkeypatch
):
    repo = make_repo(tmp_path, PYTEST_COV_REPO_FILES)
    caller_dir = tmp_path / "caller"
    caller_dir.mkdir()
    caller_config = caller_dir / "coveragerc"
    caller_config.write_text(CALLER_PARALLEL_COVERAGE_CONFIG)
    caller_data_file = write_caller_coverage_data(caller_dir)
    monkeypatch.setenv("COVERAGE_FILE", str(caller_dir / ".coverage"))
    monkeypatch.setenv("COVERAGE_RCFILE", str(caller_config))

    run = sourcing.run_repo_pytest_cov(repo)

    assert caller_data_file.exists()
    assert run["hits_by_file"]["cart.py"] == {1: 1, 2: 1, 5: 1, 6: 0}


@pytest.mark.parametrize("failure", FALL_THROUGH_CASES, ids=FALL_THROUGH_IDS)
def test_should_fall_through_to_the_global_tool_when_the_repo_pytest_cov_crashes_or_writes_no_coverage_data(
    tmp_path, monkeypatch, failure
):
    measured = measure_cart_with_stub(tmp_path, monkeypatch, failure.stub)

    assert_fell_through_to_global(tmp_path, measured, {
        "metric": "coverage", "language": "python", "source": GLOBAL_COVERAGE_PY_SOURCE,
        "exit_class": failure.exit_class, "side_pr_candidate": failure.candidate,
    }, failure.attempts)


def test_should_fall_through_to_the_global_tool_after_one_try_when_the_repo_pytest_cov_times_out(
    tmp_path, monkeypatch
):
    repo = make_repo(tmp_path, PYTEST_COV_REPO_FILES)
    install_repo_tool_that_always_times_out(tmp_path, monkeypatch)
    global_calls = []
    install_global_collector(monkeypatch, global_calls, GLOBAL_HITS)
    coverage_run = coverage_run_for(repo, tmp_path, policy=headroom_policy())
    records = coverage_records_of(tmp_path, cart_target(repo), coverage_run)

    assert_fell_through_to_global(tmp_path, (coverage_run, records, global_calls), {
        "metric": "coverage", "language": "python", "source": GLOBAL_COVERAGE_PY_SOURCE,
        "exit_class": "timeout", "side_pr_candidate": "repo pytest-cov timed out at 240s",
    }, 1)


def test_should_read_measurements_as_valid_when_the_repo_pytest_cov_misses_its_own_fail_under_threshold(
    tmp_path, monkeypatch
):
    coverage_run, records, global_calls = measure_cart_with_stub(
        tmp_path, monkeypatch, PYTEST_COV_THRESHOLD_STUB
    )

    (source,) = coverage_run.sources
    assert source["exit_class"] == "repo_threshold"
    assert source["source"] == PYTEST_COV_SOURCE
    assert [record["value"] for record in records] == [92]
    assert global_calls == []


def test_should_classify_a_non_zero_run_reporting_failed_tests_as_a_red_build_not_a_tooling_gap(
    tmp_path, monkeypatch
):
    coverage_run, records, global_calls = measure_cart_with_stub(
        tmp_path, monkeypatch, PYTEST_FAILED_TESTS_STUB
    )

    (source,) = coverage_run.sources
    assert source["exit_class"] == "failed_tests"
    assert source["source"] == PYTEST_COV_SOURCE
    assert [(record["value"], record["pessimistic"]) for record in records] == [(0, True)]
    assert global_calls == []


# uv 0.13.10's own stderr when it cannot reach the package
# index, and when the index has no such package.
UV_FETCH_FAILURE = subprocess.CompletedProcess(
    [], 2, "",
    "error: Request failed after 3 retries in 12.4s\n"
    "  cause: Failed to fetch: https://pypi.org/simple/pytest-cov/\n"
    "  cause: error sending request for url (https://pypi.org/simple/pytest-cov/)\n"
    "  cause: client error (Connect)\n"
    "  cause: dns error\n"
    "  cause: error resolving DNS\n"
    "  cause: failed to lookup address information: nodename nor servname provided, or not known\n",
)
UV_RESOLUTION_FAILURE = subprocess.CompletedProcess(
    [], 1, "",
    "error: No solution found when resolving `--with` dependencies\n"
    "  cause: Because pytest-cov was not found in the package registry and you require pytest-cov,"
    " we can conclude that your requirements are unsatisfiable.\n",
)
PYTEST_FAILED_TESTS = subprocess.CompletedProcess(
    [], 1, "=========== 2 failed, 10 passed in 0.31s ===========\n", "",
)
PYTEST_PASSED = subprocess.CompletedProcess([], 0, "=========== 12 passed in 0.31s ===========\n", "")


def stub_run_command(monkeypatch, results):
    """Replays `results` as the `uv run ... pytest` outcomes,
    writing the cart lcov for each passing run, and returns
    the commands it received."""
    commands = []

    def run_command(command, cwd=None, env=None, timeout=None):
        commands.append(command)
        result = results.pop(0)
        if result.returncode == 0:
            (report_argument,) = [word for word in command if word.startswith("--cov-report=lcov:")]
            Path(report_argument.removeprefix("--cov-report=lcov:")).write_text(
                CART_LCOV.replace("SF:src/cart.js", "SF:cart.py")
            )
        return result

    monkeypatch.setattr(sourcing, "run_command", run_command)
    return commands


def exit_class_of_pytest_cov_run(repo):
    """How the repo pytest-cov run ended, whether it measured
    or raised."""
    try:
        return sourcing.run_repo_pytest_cov(repo)["exit_class"]
    except sourcing.RepoToolFailure as failure:
        return failure.exit_class


@pytest.mark.parametrize(
    "uv_failure", [UV_FETCH_FAILURE, UV_RESOLUTION_FAILURE], ids=["index-unreachable", "pytest-cov-unresolved"]
)
def test_should_retry_the_repo_pytest_cov_once_from_the_uv_cache_when_uv_could_not_fetch_or_resolve_pytest_cov(
    tmp_path, monkeypatch, uv_failure
):
    commands = stub_run_command(monkeypatch, [uv_failure, PYTEST_PASSED])

    exit_class = exit_class_of_pytest_cov_run(tmp_path)

    assert exit_class == sourcing.PASSED
    assert [command[:3] for command in commands] == [["uv", "run", "--with"], ["uv", "run", "--offline"]]


def test_should_not_retry_the_repo_pytest_cov_when_pytest_ran_and_tests_failed(tmp_path, monkeypatch):
    commands = stub_run_command(monkeypatch, [PYTEST_FAILED_TESTS, PYTEST_PASSED])

    exit_class = exit_class_of_pytest_cov_run(tmp_path)

    assert exit_class == sourcing.FAILED_TESTS
    assert len(commands) == 1


def test_should_run_the_repo_pytest_cov_once_without_offline_mode_when_it_passes(tmp_path, monkeypatch):
    commands = stub_run_command(monkeypatch, [PYTEST_PASSED])

    sourcing.run_repo_pytest_cov(tmp_path)

    assert len(commands) == 1
    assert "--offline" not in commands[0]


def test_should_read_0_percent_coverage_from_the_repo_pytest_cov_when_it_collected_no_tests(
    tmp_path, monkeypatch
):
    coverage_run, records, global_calls = measure_cart_with_stub(
        tmp_path, monkeypatch, PYTEST_NO_TESTS_STUB
    )

    (source,) = coverage_run.sources
    assert source["source"] == PYTEST_COV_SOURCE
    assert [(record["value"], record.get("pessimistic")) for record in records] == [(0, None)]
    assert global_calls == []


# A repo whose test imports legacy.py, so coverage lists it
# unless a config omits it. No coverage config by default.
LEGACY_IMPORTED_REPO_FILES = {
    "cart.py": CART_MODULE,
    "legacy.py": LEGACY_MODULE,
    "test_cart.py": (
        "from cart import total\n"
        "from legacy import archive\n"
        "\n"
        "\n"
        "def test_total():\n"
        "    assert total(10, 3) == 30\n"
        "\n"
        "\n"
        "def test_archive():\n"
        "    assert archive(7) == 7\n"
    ),
}
LEGACY_HITS = {1: 1, 2: 1}
OMIT_LEGACY_PYPROJECT = '[tool.coverage.run]\nomit = ["legacy.py"]\n'
OMIT_LEGACY_INI = "[coverage:run]\nomit = legacy.py\n"
OMIT_LEGACY_COVERAGERC = "[run]\nomit = legacy.py\n"
INI_OMIT_CASES = [("setup.cfg", OMIT_LEGACY_INI), ("tox.ini", OMIT_LEGACY_INI)]
BASE_OMIT_CASES = [("pyproject.toml", OMIT_LEGACY_PYPROJECT), *INI_OMIT_CASES]


def hits_with_configs(tmp_path, base_configs, branch_configs):
    """The repo pytest-cov hits when the base ref commits
    `base_configs` and the working tree then adds
    `branch_configs`."""
    repo = make_repo(tmp_path, {**LEGACY_IMPORTED_REPO_FILES, **base_configs})
    for name, text in branch_configs.items():
        (repo / name).write_text(text)
    return sourcing.run_repo_pytest_cov(repo, base_ref="HEAD")["hits_by_file"]


def test_should_keep_measuring_an_omitted_file_when_the_branch_adds_the_omit_to_its_pyproject_toml_and_the_base_ref_has_no_coverage_config(
    tmp_path,
):
    hits = hits_with_configs(tmp_path, {}, {"pyproject.toml": OMIT_LEGACY_PYPROJECT})

    assert hits["legacy.py"] == LEGACY_HITS


@pytest.mark.parametrize(("name", "branch_text"), INI_OMIT_CASES, ids=["setup.cfg", "tox.ini"])
def test_should_keep_measuring_an_omitted_file_when_the_branch_adds_the_omit_to_its_setup_cfg_or_tox_ini_and_the_base_ref_has_no_coverage_config(
    tmp_path, name, branch_text
):
    hits = hits_with_configs(tmp_path, {}, {name: branch_text})

    assert hits["legacy.py"] == LEGACY_HITS


@pytest.mark.parametrize(("name", "base_text"), BASE_OMIT_CASES, ids=["pyproject.toml", "setup.cfg", "tox.ini"])
def test_should_omit_a_file_the_base_ref_coverage_config_omits_whichever_of_pyproject_toml_setup_cfg_or_tox_ini_holds_it(
    tmp_path, name, base_text
):
    hits = hits_with_configs(tmp_path, {name: base_text}, {})

    assert "legacy.py" not in hits
    assert hits["cart.py"] == {1: 1, 2: 1, 5: 1, 6: 0}


def test_should_keep_measuring_an_omitted_file_when_the_branch_adds_the_omit_to_a_coveragerc_and_the_base_ref_has_no_coverage_config(
    tmp_path,
):
    hits = hits_with_configs(tmp_path, {}, {".coveragerc": OMIT_LEGACY_COVERAGERC})

    assert hits["legacy.py"] == LEGACY_HITS
