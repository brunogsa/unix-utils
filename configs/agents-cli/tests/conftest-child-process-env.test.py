import pytest
from child_process_env import with_coverage_collector_variables

PRIVATE_ENV = {"PATH": "/usr/bin:/bin", "HOME": "/tmp/fixture-home", "LANG": "en_US.UTF-8"}
COVERAGE_COLLECTOR_VARIABLES = [
    "COVERAGE_PROCESS_CONFIG",
    "COVERAGE_PROCESS_START",
    "COVERAGE_FILE",
    "COVERAGE_RCFILE",
    "NODE_V8_COVERAGE",
]


@pytest.fixture
def caller_without_coverage(monkeypatch):
    for name in COVERAGE_COLLECTOR_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


@pytest.mark.parametrize("name", COVERAGE_COLLECTOR_VARIABLES)
def test_should_pass_a_coverage_collector_variable_the_caller_exports_to_the_child(
    caller_without_coverage, child_process_env, name
):
    caller_without_coverage.setenv(name, "/tmp/coverage-run/setting")

    assert child_process_env(PRIVATE_ENV) == {**PRIVATE_ENV, name: "/tmp/coverage-run/setting"}


def test_should_give_the_child_only_the_private_env_when_no_coverage_collector_runs(
    caller_without_coverage, child_process_env
):
    caller_without_coverage.setenv("GITHUB_TOKEN", "ghp_exampleTokenNotReal0000000000000000")

    assert child_process_env(PRIVATE_ENV) == PRIVATE_ENV


def test_should_keep_the_private_home_over_the_callers_home(caller_without_coverage, child_process_env):
    caller_without_coverage.setenv("HOME", "/Users/caller")
    caller_without_coverage.setenv("COVERAGE_FILE", "/tmp/coverage-run/.coverage")

    assert child_process_env(PRIVATE_ENV).get("HOME") == "/tmp/fixture-home"


def test_should_keep_a_coverage_variable_the_private_env_sets_over_the_callers(
    caller_without_coverage, child_process_env
):
    caller_without_coverage.setenv("COVERAGE_FILE", "/tmp/coverage-run/.coverage")
    private_env = {**PRIVATE_ENV, "COVERAGE_FILE": "/tmp/fixture-home/.coverage"}

    assert child_process_env(private_env).get("COVERAGE_FILE") == "/tmp/fixture-home/.coverage"


def test_should_let_a_module_level_helper_pass_the_coverage_variables_without_a_fixture(caller_without_coverage):
    caller_without_coverage.setenv("COVERAGE_PROCESS_CONFIG", "[run]\npatch = subprocess\n")

    assert with_coverage_collector_variables(PRIVATE_ENV) == {
        **PRIVATE_ENV,
        "COVERAGE_PROCESS_CONFIG": "[run]\npatch = subprocess\n",
    }
