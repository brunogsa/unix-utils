"""Blackbox CLI tests for extract-issue-refs.py.

Every case feeds free text on stdin and reads stdout/exit code
back, so nothing depends on any file outside tmp_path or the
script itself.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts/tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
write_shell_stub = importlib.import_module("shell_stub").write_shell_stub

SCRIPT = Path(__file__).parent.parent / "extract-issue-refs.py"


def _run(text, *args):
    return run_python_cli(SCRIPT, *args, stdin=text)


def _lines(result):
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def test_jira_browse_url_yields_a_jira_reference():
    text = "Fixes https://acme.atlassian.net/browse/PAY-482 for checkout"
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], input=text, capture_output=True, text=True,
    )
    assert _lines(result) == ["jira PAY-482"]


def test_linear_url_with_trailing_slug_yields_a_linear_reference():
    text = "See https://linear.app/acme/issue/ACME-2117/fix-login-redirect"
    assert _lines(_run(text)) == ["linear ACME-2117"]


def test_bare_key_yields_an_unknown_tracker_reference():
    assert _lines(_run("Implements PAY-482 as discussed")) == ["unknown PAY-482"]


def test_same_key_bare_and_in_a_url_collapses_to_one_line_with_the_url_tracker():
    text = (
        "PAY-482 retries the charge\n"
        "Ticket: https://acme.atlassian.net/browse/PAY-482\n"
    )
    assert _lines(_run(text)) == ["jira PAY-482"]


def test_markdown_link_to_a_jira_issue_resolves_to_a_single_jira_reference():
    text = "[PAY-482](https://acme.atlassian.net/browse/PAY-482)"
    assert _lines(_run(text)) == ["jira PAY-482"]


def test_bare_keys_keep_first_appearance_order_within_their_group():
    text = "ZED-9 then ABC-1 then ZED-9 again"
    assert _lines(_run(text)) == ["unknown ZED-9", "unknown ABC-1"]


def test_url_backed_reference_is_listed_before_a_bare_key_that_appears_earlier():
    text = (
        "Encoding UTF-8, hashing SHA-256, dates ISO-8601, COVID-19, CVE-2024.\n"
        "See https://linear.app/acme/issue/ACME-2117/x\n"
        "Closes PROJ-123\n"
    )
    lines = _lines(_run(text))
    assert lines[0] == "linear ACME-2117"
    assert "unknown PROJ-123" in lines
    assert lines.index("unknown PROJ-123") > 0


def test_two_url_references_precede_two_bare_keys_each_group_in_appearance_order():
    text = (
        "ZED-9 then https://linear.app/acme/issue/MID-5 then ABC-1 "
        "then https://acme.atlassian.net/browse/PAY-482"
    )
    assert _lines(_run(text)) == [
        "linear MID-5", "jira PAY-482", "unknown ZED-9", "unknown ABC-1",
    ]


def test_every_key_is_listed_with_no_cap_on_how_many_a_text_names():
    keys = [f"REL-{n}" for n in range(1, 41)]
    assert _lines(_run(" ".join(keys))) == [f"unknown {key}" for key in keys]


def test_key_inside_a_branch_name_is_found():
    assert _lines(_run("branch feat/PROJ-123-fix is ready")) == ["unknown PROJ-123"]


def test_key_wrapped_in_parentheses_is_found():
    assert _lines(_run("done (PROJ-123)")) == ["unknown PROJ-123"]


def test_key_followed_by_a_period_is_found():
    assert _lines(_run("Closes PROJ-123.")) == ["unknown PROJ-123"]


def test_key_glued_to_a_preceding_letter_is_not_a_key():
    assert _lines(_run("abcPROJ-123")) == []


def test_lowercase_key_is_not_a_key():
    assert _lines(_run("proj-123")) == []


def test_lowercase_key_shaped_text_is_ignored_because_bare_keys_match_only_in_uppercase():
    assert _lines(_run("encoded as utf-8 text, ticket proj-123")) == []


def test_uppercase_utf_eight_in_free_text_is_reported_as_an_unknown_key():
    assert _lines(_run("encoded as UTF-8 text")) == ["unknown UTF-8"]


def test_key_followed_by_more_digits_than_allowed_is_not_a_key():
    assert _lines(_run("PROJ-12345678")) == []


def test_linear_url_with_a_lowercase_key_is_emitted_uppercased():
    text = "https://linear.app/acme/issue/acme-2117/some-slug"
    assert _lines(_run(text)) == ["linear ACME-2117"]


def test_empty_stdin_gives_empty_stdout_and_exit_zero():
    result = _run("")
    assert result.returncode == 0
    assert result.stdout == ""


def test_help_prints_usage_on_stdout_and_exits_zero():
    result = _run("", "--help")
    assert result.returncode == 0
    assert "usage" in result.stdout.lower()


def test_unknown_flag_exits_two_with_a_message_on_stderr():
    result = _run("PROJ-1", "--bogus")
    assert result.returncode == 2
    assert result.stderr != ""


def test_a_cap_flag_is_rejected_because_no_cap_exists():
    result = _run("AAA-1 BBB-2", "--max", "1")
    assert result.returncode == 2
    assert result.stdout == ""


# Shared intent-fetch step: ref extraction


# A listing timeout far above any exec stall seen under load, so
# a stub that is merely slow to start never reads as timed out.
#
# The 30s default once expired on a plain echo stub during a
# loaded parallel run.
GENEROUS_LISTING_TIMEOUT_SECONDS = "600"


def _write_jira_entry_point(tmp_path, body):
    """Fake jira.py under tmp_path/home: a bash script that
    answers only the Jira project listing request."""
    entry_point = tmp_path / "home/unix-utils/configs/ai-docs/agents-cli/scripts/jira/jira.py"
    entry_point.parent.mkdir(parents=True, exist_ok=True)
    write_shell_stub(
        entry_point,
        "#!/bin/bash\n"
        '[ "$*" = "jira-api-request GET /rest/api/3/project" ] || { echo "unexpected call: $*" >&2; exit 2; }\n'
        f"{body}",
    )


def _make_key_listings(tmp_path, linear_teams, jira_projects, linear_error=None,
                       linear_sleep_seconds=None):
    """Fake `linear team list` and Jira project listing under
    tmp_path. Each call is logged to linear-listed.log and
    jira-listed.log. Returns the env."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    rows = "".join(f"{team}  {team.title()} team\n" for team in linear_teams)
    error_line = f'echo "{linear_error}" >&2; exit 1\n' if linear_error else ""

    # exec, so no sleep child outlives a killed bash holding the
    # stderr pipe open.
    sleep_line = f"exec sleep {linear_sleep_seconds}\n" if linear_sleep_seconds else ""
    linear = bin_dir / "linear"
    write_shell_stub(
        linear,
        "#!/bin/bash\n"
        f'echo "$@" >> "{tmp_path}/linear-listed.log"\n'
        f"{sleep_line}"
        f"{error_line}"
        f"printf '%s' '{rows}'\n",
    )
    projects = json.dumps([{"key": key} for key in jira_projects])
    _write_jira_entry_point(
        tmp_path,
        f'echo "$@" >> "{tmp_path}/jira-listed.log"\n'
        f"echo '{projects}'\n",
    )
    env = dict(os.environ)
    env["HOME"] = str(tmp_path / "home")
    env["PATH"] = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"
    env["JIRA_URL"] = "https://acme.atlassian.net"
    env["EXTRACT_ISSUE_REFS_LISTING_TIMEOUT_SECONDS"] = GENEROUS_LISTING_TIMEOUT_SECONDS
    return env


def _run_known_only(text, env):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--known-prefixes-only"],
        input=text, capture_output=True, text=True, env=env,
    )


def _call_count(tmp_path, name):
    log = tmp_path / name
    return len(log.read_text().splitlines()) if log.exists() else 0


class TestSharedIntentFetchRefExtraction:
    def test_sha_and_utf_in_a_pr_body_are_no_linked_ref_when_neither_tracker_lists_them(self, tmp_path):
        env = _make_key_listings(tmp_path, ["ABC"], ["PAY"])
        text = "Hash with SHA-256 over UTF-8 text. Closes ABC-12 and PAY-7."
        result = _run_known_only(text, env)
        assert result.returncode == 0, result.stderr
        assert result.stdout.splitlines() == ["unknown ABC-12", "unknown PAY-7"]
        assert _call_count(tmp_path, "linear-listed.log") == 1
        assert _call_count(tmp_path, "jira-listed.log") == 1

    def test_stops_with_exit_three_naming_the_key_listing_and_its_error_when_the_linear_team_listing_answers_401(self, tmp_path):
        env = _make_key_listings(tmp_path, [], [], linear_error="HTTP 401 Unauthorized")
        result = _run_known_only("Mentions SHA-256", env)
        assert result.returncode == 3
        assert "linear team list" in result.stderr
        assert "401" in result.stderr

    def test_stops_with_exit_three_naming_the_linear_team_listing_as_timed_out_when_it_outlasts_the_listing_timeout_set_in_the_environment(self, tmp_path):
        env = _make_key_listings(tmp_path, [], [], linear_sleep_seconds=5)
        env["EXTRACT_ISSUE_REFS_LISTING_TIMEOUT_SECONDS"] = "1"
        result = _run_known_only("Mentions SHA-256", env)
        assert result.returncode == 3
        assert "linear team list" in result.stderr
        assert "timed out" in result.stderr

    def test_rejects_a_listing_timeout_that_is_not_a_positive_number_with_exit_two_naming_the_variable(self, tmp_path):
        env = _make_key_listings(tmp_path, ["ABC"], [])
        env["EXTRACT_ISSUE_REFS_LISTING_TIMEOUT_SECONDS"] = "soon"
        result = _run_known_only("Closes ABC-12", env)
        assert result.returncode == 2
        assert "EXTRACT_ISSUE_REFS_LISTING_TIMEOUT_SECONDS" in result.stderr
        assert _call_count(tmp_path, "linear-listed.log") == 0

    def test_skips_the_jira_listing_when_linear_lists_every_prefix_even_with_jira_url_unset(self, tmp_path):
        env = _make_key_listings(tmp_path, ["ABC"], ["PAY"])
        env.pop("JIRA_URL")
        result = _run_known_only("Closes ABC-12", env)
        assert result.returncode == 0, result.stderr
        assert result.stdout.splitlines() == ["unknown ABC-12"]
        assert _call_count(tmp_path, "jira-listed.log") == 0

    def test_stops_with_exit_three_naming_the_jira_project_list_when_the_listing_is_not_json(self, tmp_path):
        env = _make_key_listings(tmp_path, [], [])
        _write_jira_entry_point(tmp_path, "echo 'not json'\n")
        result = _run_known_only("Mentions SHA-256", env)
        assert result.returncode == 3
        assert "jira project list" in result.stderr

    def test_stops_with_exit_three_naming_jira_url_when_it_is_unset_and_linear_lists_no_sha_team(self, tmp_path):
        env = _make_key_listings(tmp_path, ["ABC"], ["SHA"])
        env.pop("JIRA_URL")
        result = _run_known_only("Mentions SHA-256", env)
        assert result.returncode == 3
        assert "JIRA_URL" in result.stderr
        assert _call_count(tmp_path, "jira-listed.log") == 0
