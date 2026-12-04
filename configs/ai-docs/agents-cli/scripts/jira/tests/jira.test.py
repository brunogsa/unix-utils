"""jira.py's entry point: help, and refusing an unknown or
missing subcommand."""

import pytest
from jira_support import run_jira

SUBCOMMANDS = [
    "jira-validate-env", "jira-api-request", "jira-check-error",
    "query-jira", "get-jira-issue", "create-jira-issue", "update-jira-issue",
    "upsert-jira-issue", "delete-jira-issue",
    "get-jira-links", "link-jira-issues", "delete-jira-link", "bulk-link-jira-issues",
    "get-jira-transitions", "transition-jira-issue",
    "md-to-adf", "create-jira-issue-from-md", "update-jira-issue-from-md",
    "fetch-jira-review-context",
]


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_help_lists_every_subcommand_on_stdout_with_exit_zero(env, flag):
    result = run_jira(env, flag)

    assert result.returncode == 0
    assert result.stderr == ""
    missing = [name for name in SUBCOMMANDS if f"  {name} " not in result.stdout]
    assert missing == []


def test_an_unknown_subcommand_is_refused_with_exit_two_naming_it(env, jira):
    result = run_jira(env, "get-jira-issues", "PROJ-1")

    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == "jira.py: unknown subcommand 'get-jira-issues'; see jira.py --help\n"
    assert jira.requests == []


def test_no_subcommand_is_refused_with_exit_two_pointing_at_help(env):
    result = run_jira(env)

    assert result.returncode == 2
    assert result.stdout == ""
    assert result.stderr == "jira.py: missing subcommand; see jira.py --help\n"
