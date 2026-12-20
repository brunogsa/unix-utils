"""Blackbox CLI tests for fetch-issue-context.py.

Every fixture is a fake `linear` executable and a fake Jira
helper script written under tmp_path, with HOME and PATH
pointed at them, so no case touches a real tracker or the
user's real skills tree.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts/tests"))

write_shell_stub = importlib.import_module("shell_stub").write_shell_stub
run_with_fresh_package = importlib.import_module("python_cli").run_with_fresh_package

SCRIPT = Path(__file__).parent.parent / "fetch-issue-context.py"
CHECKER = Path(__file__).resolve().parents[4] / "scripts/review-verdict/check-finding-bodies.py"

LINEAR_KEY = "ACME-2117"
LINEAR_BLOCK = "# ACME-2117: Fix login redirect\n\nUsers land on a blank page."
JIRA_KEY = "PAY-482"
JIRA_BLOCK = "## Jira Card: PAY-482 - Retry failed charges\n\nCharges retry twice."
UNKNOWN_KEY = "NOPE-1"
JIRA_CREDENTIALS = {"JIRA_EMAIL": "dev@example.com", "JIRA_API_TOKEN": "token-for-tests"}

# The self-deadline tests pair a stub that sleeps far past the
# --deadline with one that answers at once.
#
# On a loaded machine (load average 30-53) the instant stub
# took over 1.5 s to finish, so the deadline must leave it a
# wide margin while staying well short of the slow stub's sleep.
SELF_DEADLINE_SECONDS = "8"
SLOW_FETCH_SECONDS = 30


def _make_linear(
    tmp_path, sleep_seconds=0, fail_after_output=False, spawn_marker_child=False, slow_first_start=False,
):
    """Fake `linear` on a PATH dir: prints LINEAR_BLOCK for
    LINEAR_KEY, exits 1 otherwise, and appends its argv to
    argv.log.

    fail_after_output makes the hit path print LINEAR_BLOCK and
    then exit 1.
    spawn_marker_child makes it start a background child that
    sleeps 30 s and only then writes
    tmp_path/child-finished.marker, records its pid in
    tmp_path/child.pid, then waits on it.

    slow_first_start makes only its first invocation stall 1.5 s
    before anything else, the way a loaded machine delays a
    fresh process, so a 1 s timeout kills it before it can spawn
    the child."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    script = bin_dir / "linear"

    # && keeps a sleep killed before its subshell from writing
    # the marker.
    child = (
        f'(sleep 30 && touch "{tmp_path}/child-finished.marker") &\n'
        f'echo $! > "{tmp_path}/child.pid"\nwait\n'
        if spawn_marker_child else ""
    )
    stall = (
        f'if [ ! -e "{tmp_path}/slow-start.done" ]; then touch "{tmp_path}/slow-start.done"; sleep 1.5; fi\n'
        if slow_first_start else ""
    )
    hit_exit = 1 if fail_after_output else 0
    delay = f"sleep {sleep_seconds}\n" if sleep_seconds else ""
    write_shell_stub(
        script,
        "#!/bin/bash\n"
        f"{stall}"
        f'echo "$@" >> "{tmp_path}/argv.log"\n'
        f"{delay}"
        f"{child}"
        f'if [ "$3" = "{LINEAR_KEY}" ]; then\n'
        f"  printf '%s\\n' '{LINEAR_BLOCK}'\n"
        f"  exit {hit_exit}\n"
        "fi\n"
        "echo 'Failed to view issue: Could not find referenced Issue.' >&2\n"
        "exit 1\n",
    )
    return bin_dir


def _write_jira_entry_point(home, body):
    """Fake jira.py under home: a bash script that answers only
    the fetch-jira-review-context subcommand, its key in $2."""
    entry_point = home / "unix-utils/configs/ai-docs/agents-cli/scripts/jira/jira.py"
    entry_point.parent.mkdir(parents=True, exist_ok=True)
    write_shell_stub(
        entry_point,
        "#!/bin/bash\n"
        '[ "$1" = "fetch-jira-review-context" ] || { echo "unexpected subcommand: $1" >&2; exit 2; }\n'
        f"{body}",
    )


def _make_jira_helper(tmp_path):
    """Fake Jira entry point under tmp_path/home, records each
    call in jira-called.log."""
    _write_jira_entry_point(
        tmp_path / "home",
        f'echo "$2" >> "{tmp_path}/jira-called.log"\n'
        f'if [ "$2" = "{JIRA_KEY}" ]; then\n'
        f"  printf '%s\\n' '{JIRA_BLOCK}'\n"
        "  exit 0\n"
        "fi\n"
        "exit 1\n",
    )


def _env(
    tmp_path,
    jira_url: "str | None" = "https://acme.atlassian.net",
    with_linear=True,
    sleep_seconds=0,
    fail_after_output=False,
    spawn_marker_child=False,
    slow_first_start=False,
):
    """Environment with HOME at the fixture tree and PATH
    holding the fake linear first (or, when absent, only the
    system dirs bash needs)."""
    env = dict(os.environ)
    env["HOME"] = str(tmp_path / "home")
    if with_linear:
        env["PATH"] = f"{_make_linear(tmp_path, sleep_seconds, fail_after_output, spawn_marker_child, slow_first_start)}{os.pathsep}{os.environ['PATH']}"
    else:
        env["PATH"] = _path_without_linear()
    if jira_url is None:
        env.pop("JIRA_URL", None)
    else:
        env["JIRA_URL"] = jira_url
        env.update(JIRA_CREDENTIALS)
    return env


def _path_without_linear():
    dirs = [d for d in os.environ["PATH"].split(os.pathsep) if not (Path(d) / "linear").exists()]
    return os.pathsep.join(dirs)


def _is_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _run(stdin, env, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        input=stdin, capture_output=True, text=True, env=env,
    )


def _run_in_process(stdin, env, *args):
    return run_with_fresh_package("issue_context", SCRIPT, *args, stdin=stdin, env=env)


def test_linear_reference_is_fetched_through_the_cli_with_the_three_no_flags(tmp_path):
    _make_jira_helper(tmp_path)
    result = _run(f"linear {LINEAR_KEY}\n", _env(tmp_path))
    assert result.returncode == 0, result.stderr
    assert LINEAR_BLOCK in result.stdout
    argv = (tmp_path / "argv.log").read_text()
    for flag in ("--no-comments", "--no-pager", "--no-download"):
        assert flag in argv
    assert f"issue view {LINEAR_KEY}" in argv
    assert f"fetched linear {LINEAR_KEY}" in result.stderr


def test_jira_reference_is_fetched_through_the_helper_when_jira_url_is_set(tmp_path):
    _make_jira_helper(tmp_path)
    result = _run(f"jira {JIRA_KEY}\n", _env(tmp_path))
    assert result.returncode == 0, result.stderr
    assert JIRA_BLOCK in result.stdout
    assert f"fetched jira {JIRA_KEY}" in result.stderr


def test_jira_reference_is_skipped_with_exit_one_when_jira_url_is_unset(tmp_path):
    _make_jira_helper(tmp_path)
    result = _run_in_process(f"jira {JIRA_KEY}\n", _env(tmp_path, jira_url=None))
    assert result.returncode == 1
    assert result.stdout == ""
    assert "JIRA_URL unset" in result.stderr
    assert not (tmp_path / "jira-called.log").exists()


def test_unknown_reference_that_jira_misses_is_fetched_from_linear(tmp_path):
    _make_jira_helper(tmp_path)
    result = _run_in_process(f"unknown {LINEAR_KEY}\n", _env(tmp_path))
    assert result.returncode == 0, result.stderr
    assert LINEAR_BLOCK in result.stdout
    assert (tmp_path / "jira-called.log").read_text().strip() == LINEAR_KEY
    assert f"fetched linear {LINEAR_KEY}" in result.stderr


def test_unknown_reference_goes_straight_to_linear_when_jira_url_is_unset(tmp_path):
    _make_jira_helper(tmp_path)
    result = _run_in_process(f"unknown {LINEAR_KEY}\n", _env(tmp_path, jira_url=None))
    assert result.returncode == 0, result.stderr
    assert LINEAR_BLOCK in result.stdout
    assert not (tmp_path / "jira-called.log").exists()


def test_two_references_print_two_snippets_in_input_order_separated_by_one_blank_line(tmp_path):
    _make_jira_helper(tmp_path)
    result = _run(f"jira {JIRA_KEY}\nlinear {LINEAR_KEY}\n", _env(tmp_path))
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == f"{JIRA_BLOCK}\n\n{LINEAR_BLOCK}"


def test_reference_nobody_has_gives_empty_stdout_a_not_found_note_and_exit_one(tmp_path):
    _make_jira_helper(tmp_path)
    result = _run_in_process(f"unknown {UNKNOWN_KEY}\n", _env(tmp_path))
    assert result.returncode == 1
    assert result.stdout == ""
    assert f"{UNKNOWN_KEY} not found (tried jira, linear)" in result.stderr


def test_one_hit_and_one_miss_prints_the_hit_and_exits_one(tmp_path):
    _make_jira_helper(tmp_path)
    result = _run(f"linear {LINEAR_KEY}\nlinear {UNKNOWN_KEY}\n", _env(tmp_path))
    assert result.returncode == 1
    assert LINEAR_BLOCK in result.stdout
    assert f"{UNKNOWN_KEY} not found" in result.stderr


def test_empty_stdin_exits_zero_with_empty_stdout(tmp_path):
    result = _run_in_process("", _env(tmp_path))
    assert result.returncode == 0
    assert result.stdout == ""


def test_linear_reference_with_no_linear_cli_on_path_exits_one_with_a_not_installed_note(tmp_path):
    _make_jira_helper(tmp_path)
    result = _run_in_process(f"linear {LINEAR_KEY}\n", _env(tmp_path, with_linear=False))
    assert result.returncode == 1
    assert f"linear skipped for {LINEAR_KEY} (linear CLI not installed)" in result.stderr


def test_linear_cli_slower_than_the_timeout_counts_as_a_miss_and_returns_promptly(tmp_path):
    _make_jira_helper(tmp_path)
    env = _env(tmp_path, sleep_seconds=SLOW_FETCH_SECONDS)

    # One process-start stall under load can push a single run
    # past its margin, so retry with a doubled timeout, as the
    # child-cleanup test below does. The fake sleeps 30 s, so a
    # run that waited for it still fails every bound.
    for timeout_seconds in (1, 2, 4):
        started = time.monotonic()
        result = _run(f"linear {LINEAR_KEY}\n", env, "--timeout", str(timeout_seconds))
        elapsed = time.monotonic() - started
        assert result.returncode == 1
        assert "timed out" in result.stderr
        if elapsed < timeout_seconds + 3:
            break
    assert elapsed < timeout_seconds + 3, elapsed


def test_malformed_line_exits_two(tmp_path):
    result = _run_in_process("just-one-token\n", _env(tmp_path))
    assert result.returncode == 2
    assert result.stderr != ""


def test_help_exits_zero_with_usage_on_stdout(tmp_path):
    result = _run("", _env(tmp_path), "--help")
    assert result.returncode == 0
    assert "usage" in result.stdout.lower()


def test_help_exits_zero_when_run_in_isolated_mode_from_another_directory(tmp_path):
    # Isolated mode (-I) leaves the script's own directory off
    # sys.path; the script reads downloaded ticket text, so it
    # is run that way.
    result = subprocess.run(
        [sys.executable, "-I", str(SCRIPT), "--help"],
        capture_output=True, text=True, env=_env(tmp_path), cwd=tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert "usage" in result.stdout.lower()


def test_non_positive_timeout_exits_two_with_empty_stdout(tmp_path):
    for value in ("0", "-1"):
        result = _run_in_process(f"linear {LINEAR_KEY}\n", _env(tmp_path), "--timeout", value)
        assert result.returncode == 2, value
        assert result.stdout == "", value


def test_linear_cli_that_prints_the_issue_and_then_fails_counts_as_a_miss(tmp_path):
    _make_jira_helper(tmp_path)
    env = _env(tmp_path, fail_after_output=True)
    result = _run_in_process(f"linear {LINEAR_KEY}\n", env)
    assert result.returncode == 1
    assert result.stdout == ""
    assert f"{LINEAR_KEY} not found" in result.stderr


def test_unknown_reference_with_no_jira_url_and_no_linear_cli_is_skipped_naming_both_reasons(tmp_path):
    _make_jira_helper(tmp_path)
    result = _run_in_process(f"unknown {LINEAR_KEY}\n", _env(tmp_path, jira_url=None, with_linear=False))
    assert result.returncode == 1
    assert result.stdout == ""
    assert "JIRA_URL unset" in result.stderr
    assert "linear CLI not installed" in result.stderr


def test_unknown_reference_skipped_by_jira_and_missed_by_linear_logs_one_line_with_both_outcomes(tmp_path):
    _make_jira_helper(tmp_path)
    result = _run_in_process(f"unknown {UNKNOWN_KEY}\n", _env(tmp_path, jira_url=None))
    assert result.returncode == 1
    outcome_lines = [line for line in result.stderr.splitlines() if UNKNOWN_KEY in line]
    assert len(outcome_lines) == 1
    assert "not found (tried linear)" in outcome_lines[0]
    assert "jira skipped: JIRA_URL unset" in outcome_lines[0]


def test_outcome_lines_on_stderr_follow_the_input_order_of_three_references(tmp_path):
    _make_jira_helper(tmp_path)
    result = _run(
        f"linear {UNKNOWN_KEY}\njira {JIRA_KEY}\nlinear {LINEAR_KEY}\n", _env(tmp_path),
    )
    assert result.returncode == 1
    positions = [result.stderr.index(key) for key in (UNKNOWN_KEY, JIRA_KEY, LINEAR_KEY)]
    assert positions == sorted(positions)


def _read_pid(pid_file):
    """Return the pid in pid_file, or None while it is missing
    or empty, as when a kill lands between the shell opening it
    and writing it."""
    try:
        text = pid_file.read_text().strip()
    except FileNotFoundError:
        return None
    return int(text) if text else None


def test_timeout_also_kills_the_children_the_linear_cli_spawned(tmp_path):
    _make_jira_helper(tmp_path)
    env = _env(tmp_path, spawn_marker_child=True, slow_first_start=True)
    marker = tmp_path / "child-finished.marker"
    pid_file = tmp_path / "child.pid"

    # A loaded machine can burn the timeout before the fake CLI
    # records its child, so that run proves nothing about
    # cleanup. Under 36 busy loops on 12 cores, 3 runs at 1 s
    # all missed in 12 of 30 tries.
    #
    # Retry with a doubled timeout until one run records it; the
    # fake waits 30 s on its child, so every run still times
    # out. A script that leaves the child alive still fails
    # below, because the pid file exists then.
    timeout_seconds = 1
    give_up_at = time.monotonic() + 30
    child_pid = None
    while child_pid is None and time.monotonic() < give_up_at:
        started = time.monotonic()
        result = _run(f"linear {LINEAR_KEY}\n", env, "--timeout", str(timeout_seconds))
        elapsed = time.monotonic() - started
        assert result.returncode == 1
        assert "timed out" in result.stderr
        assert elapsed < timeout_seconds + 3, elapsed
        child_pid = _read_pid(pid_file)
        timeout_seconds *= 2
    assert child_pid is not None, f"the fake linear CLI never recorded its child's pid in {pid_file} within 30 s"
    deadline = time.monotonic() + 3
    while _is_alive(child_pid) and time.monotonic() < deadline:
        time.sleep(0.02)
    survived = _is_alive(child_pid)
    if survived:
        os.kill(child_pid, signal.SIGKILL)
    assert not survived
    assert not marker.exists()


# --- Shared intent-fetch step ---------------------------------

LINEAR_TICKET = "ABC-12"
LINEAR_PROJECT = "Checkout revamp"
JIRA_PARENT_TICKET = "PAY-7"
JIRA_EPIC = "PAY-1"


def _enable_in_flight_probe(tmp_path, expected_at_once, total_calls):
    """Make the fake `linear` from _make_intent_stubs count how
    many of its copies run at once, appending each count to
    in-flight.log; returns that log's path.

    Each copy holds until expected_at_once copies run together,
    or every call has started, so a loaded machine that starts
    processes late still shows the full overlap. The wait gives
    up after about 5 s, so a serial pool fails on a count of 1
    instead of hanging.

    A count taken again after the fetch's delay catches a pool
    that runs more than expected_at_once."""
    (tmp_path / "in-flight").mkdir(exist_ok=True)
    (tmp_path / "in-flight-barrier").write_text(f"{expected_at_once} {total_calls}\n", encoding="utf-8")
    return tmp_path / "in-flight.log"


def _in_flight_probe(tmp_path):
    """Bash for the fake `linear`, inert unless
    _enable_in_flight_probe wrote its barrier file; returns the
    (before-delay, after-delay) halves."""
    barrier = tmp_path / "in-flight-barrier"
    in_flight = tmp_path / "in-flight"
    started_log = tmp_path / "started.log"
    count = '$(count_in_flight)'
    record = f'echo "{count}" >> "{tmp_path}/in-flight.log"\n'
    before = (
        f'if [ -e "{barrier}" ]; then\n'
        "shopt -s nullglob\n"
        f'count_in_flight() {{ local active=("{in_flight}"/*); echo "${{#active[@]}}"; }}\n'
        f'read -r at_once total < "{barrier}"\n'
        f': > "{in_flight}/$$"\necho "$$" >> "{started_log}"\n'
        "waited=0\n"
        f'while [ "{count}" -lt "$at_once" ] '
        f'&& [ "$(( $(wc -l < "{started_log}") ))" -lt "$total" ] '
        '&& [ "$waited" -lt 100 ]; do sleep 0.05; waited=$((waited + 1)); done\n'
        f"{record}fi\n"
    )
    after = f'if [ -e "{barrier}" ]; then\n{record}rm -f "{in_flight}/$$"\nfi\n'
    return before, after


def _make_intent_stubs(tmp_path, tickets, delays=None, errors=None, jira_errors=None):
    """Fake `linear`, `gh` and Jira helper under tmp_path.

    tickets maps a key to {"tracker": "linear"|"jira",
    "text": markdown, "project": {name, description} or None}.
    The project applies to linear only.

    delays maps a key to the seconds its fetch stalls;
    SLOW_FETCH_SECONDS outlasts any timeout or deadline a
    test sets.
    errors maps a key to the stderr text its fetch fails with,
    on both trackers.
    jira_errors does the same for the Jira helper only.
    The fakes append each call's args to linear-called.log and
    jira-called.log.
    gh only records its call in gh-called.log, so a test can
    assert no GitHub issue was fetched.
    _enable_in_flight_probe makes the fake `linear` log how
    many of its copies overlap.
    Returns the env."""
    home = tmp_path / "home"
    data = tmp_path / "data"
    data.mkdir(exist_ok=True)
    for key, ticket in tickets.items():
        (data / f"{key}.md").write_text(ticket["text"], encoding="utf-8")
        if ticket["tracker"] == "jira":
            (data / f"{key}.jira").write_text("", encoding="utf-8")
        if ticket["tracker"] == "linear":
            payload = {"identifier": key, "project": ticket.get("project")}
            (data / f"{key}.json").write_text(json.dumps(payload), encoding="utf-8")
    for key, seconds in (delays or {}).items():
        (data / f"{key}.slow").write_text(str(seconds), encoding="utf-8")
    for key, message in (errors or {}).items():
        (data / f"{key}.err").write_text(message, encoding="utf-8")
    for key, message in (jira_errors or {}).items():
        (data / f"{key}.jira-err").write_text(message, encoding="utf-8")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    linear = bin_dir / "linear"
    probe_before, probe_after = _in_flight_probe(tmp_path)
    write_shell_stub(
        linear,
        "#!/bin/bash\n"
        'key="$3"\n'
        f'echo "$@" >> "{tmp_path}/linear-called.log"\n'
        f"{probe_before}"
        f'[ -e "{data}/$key.slow" ] && sleep "$(< "{data}/$key.slow")"\n'
        f"{probe_after}"
        f'[ -e "{data}/$key.err" ] && {{ cat "{data}/$key.err" >&2; exit 1; }}\n'
        f'[ -e "{data}/$key.jira" ] && {{ echo "Issue $key not found" >&2; exit 1; }}\n'
        'ext=md; for a in "$@"; do [ "$a" = "--json" ] && ext=json; done\n'
        f'[ -e "{data}/$key.$ext" ] || {{ echo "Issue $key not found" >&2; exit 1; }}\n'
        f'IFS= read -r -d "" payload < "{data}/$key.$ext"\n'
        "printf '%s' \"$payload\"\n",
    )
    gh = bin_dir / "gh"
    write_shell_stub(gh, f'#!/bin/bash\necho "$@" >> "{tmp_path}/gh-called.log"\nexit 1\n')
    _write_jira_entry_point(
        home,
        'key="$2"\n'
        f'echo "$key" >> "{tmp_path}/jira-called.log"\n'
        f'[ -e "{data}/$key.slow" ] && sleep "$(< "{data}/$key.slow")"\n'
        f'[ -e "{data}/$key.err" ] && {{ cat "{data}/$key.err" >&2; exit 1; }}\n'
        f'[ -e "{data}/$key.jira-err" ] && {{ cat "{data}/$key.jira-err" >&2; exit 1; }}\n'
        f'[ -e "{data}/$key.md" ] || {{ echo "Issue $key not found" >&2; exit 1; }}\n'
        f'IFS= read -r -d "" payload < "{data}/$key.md"\n'
        "printf '%s' \"$payload\"\n",
    )
    env = dict(os.environ)
    env["HOME"] = str(home)
    env["PATH"] = f"{bin_dir}{os.pathsep}{os.environ['PATH']}"
    env["JIRA_URL"] = "https://acme.atlassian.net"
    env.update(JIRA_CREDENTIALS)
    return env


def _write_manifest(tmp_path, manifest):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    return path


def _intent_run(tmp_path, env, manifest, *extra, runner=_run):
    intent_dir = tmp_path / "work" / "intent"
    manifest_path = _write_manifest(tmp_path, manifest)
    result = runner("", env, "--intent-dir", str(intent_dir), "--manifest", str(manifest_path), *extra)
    return result, intent_dir


def _all_intent_text(intent_dir):
    return "\n".join(p.read_text() for p in sorted(Path(intent_dir).glob("*.md")))


STACKED_TICKETS = {
    LINEAR_TICKET: {
        "tracker": "linear",
        "text": f"# {LINEAR_TICKET}: Faster checkout\n\nCut a step.",
        "project": {"name": LINEAR_PROJECT, "description": "Make checkout shorter."},
    },
    JIRA_PARENT_TICKET: {
        "tracker": "jira",
        "text": f"## Jira Card: {JIRA_PARENT_TICKET} - Card form\n\n**Epic**: {JIRA_EPIC} - Payments overhaul",
    },
    JIRA_EPIC: {
        "tracker": "jira",
        "text": f"## Jira Card: {JIRA_EPIC} - Payments overhaul\n\nReplace the old gateway.",
    },
}

STACKED_MANIFEST = {
    "pr": {"title": "Shorten checkout", "body": f"Closes #9. See {LINEAR_TICKET}.", "branch": "feat/short-checkout"},
    "tickets": [["linear", LINEAR_TICKET]],
    "parents": [
        {"title": "Add card form", "body": "Parent body text.", "tickets": [["jira", JIRA_PARENT_TICKET]]}
    ],
}


def test_intent_step_saves_pr_parent_tickets_project_and_epic_as_md_files_and_fetches_no_github_issue(tmp_path):
    env = _make_intent_stubs(tmp_path, STACKED_TICKETS)
    result, intent_dir = _intent_run(tmp_path, env, STACKED_MANIFEST)
    assert result.returncode == 0, result.stderr
    follow_ups = _run("", env, "--intent-dir", str(intent_dir), "--follow-ups-only")
    assert follow_ups.returncode == 0, follow_ups.stderr
    text = _all_intent_text(intent_dir)
    for expected in (
        "Shorten checkout", f"Closes #9. See {LINEAR_TICKET}.", "feat/short-checkout",
        "Add card form", "Parent body text.",
        "Faster checkout", "Card form",
        LINEAR_PROJECT, "Make checkout shorter.",
        "Payments overhaul", "Replace the old gateway.",
    ):
        assert expected in text, expected
    assert not (tmp_path / "gh-called.log").exists()


def test_intent_step_exits_nonzero_naming_the_file_when_an_intent_write_fails(tmp_path):
    env = _make_intent_stubs(tmp_path, STACKED_TICKETS)
    blocker = tmp_path / "work"
    blocker.write_text("a file where the work dir should be", encoding="utf-8")
    result, _ = _intent_run(tmp_path, env, STACKED_MANIFEST)
    assert result.returncode != 0
    assert str(blocker) in result.stderr
    assert "intent-fetch failed" in result.stderr


def test_intent_step_runs_into_any_work_dir_and_writes_the_same_files(tmp_path):
    env = _make_intent_stubs(tmp_path, STACKED_TICKETS)
    manifest = _write_manifest(tmp_path, STACKED_MANIFEST)
    first_dir = tmp_path / "a" / "intent"
    second_dir = tmp_path / "b" / "deeper" / "intent"
    first = _run("", env, "--intent-dir", str(first_dir), "--manifest", str(manifest))
    second = _run("", env, "--intent-dir", str(second_dir), "--manifest", str(manifest))
    assert first.returncode == second.returncode == 0
    assert sorted(p.name for p in first_dir.glob("*.md")) == sorted(p.name for p in second_dir.glob("*.md"))
    assert _all_intent_text(first_dir) == _all_intent_text(second_dir)


def test_intent_step_exits_nonzero_naming_the_ticket_and_the_error_when_a_ref_times_out_after_its_retry(tmp_path):
    env = _make_intent_stubs(tmp_path, STACKED_TICKETS, delays={LINEAR_TICKET: SLOW_FETCH_SECONDS})

    # Two attempts at the timeout take at least twice it. A load
    # stall can still overrun the upper margin once, so retry
    # with a doubled timeout; the slow ref sleeps 30 s, so a run
    # that waited for it still fails the bound.
    for timeout_seconds in (1, 2, 4):
        started = time.monotonic()
        result, _ = _intent_run(tmp_path, env, STACKED_MANIFEST, "--timeout", str(timeout_seconds))
        elapsed = time.monotonic() - started
        assert result.returncode != 0
        assert LINEAR_TICKET in result.stderr
        assert "timed out" in result.stderr
        assert elapsed >= 2 * timeout_seconds, elapsed
        if elapsed < 2 * timeout_seconds + 6:
            break
    assert elapsed < 2 * timeout_seconds + 6, elapsed


def test_intent_step_treats_a_ticket_with_no_project_epic_or_parent_as_no_failure(tmp_path):
    tickets = {
        LINEAR_TICKET: {
            "tracker": "linear", "text": f"# {LINEAR_TICKET}: Faster checkout\n\nCut a step.", "project": None,
        },
        "PAY-9": {"tracker": "jira", "text": "## Jira Card: PAY-9 - Lone card\n\nNo epic here."},
    }
    env = _make_intent_stubs(tmp_path, tickets)
    manifest = {
        "pr": {"title": "T", "body": "B", "branch": "br"},
        "tickets": [["linear", LINEAR_TICKET], ["jira", "PAY-9"]],
        "parents": [],
    }
    result, intent_dir = _intent_run(tmp_path, env, manifest, runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    names = sorted(p.name for p in intent_dir.glob("*.md"))
    assert f"ticket-{LINEAR_TICKET}.md" in names
    assert "ticket-PAY-9.md" in names
    assert not [n for n in names if n.startswith(("project-", "epic-"))]


def _linear_ticket(key):
    return {"tracker": "linear", "text": f"# {key}: Task {key}\n\nBody of {key}.", "project": None}


def _manifest_of(tickets):
    return {"pr": {"title": "T", "body": "B", "branch": "br"}, "tickets": tickets, "parents": []}


def _logged_keys(tmp_path, name, skip_json=False):
    log = tmp_path / name
    if not log.exists():
        return []
    lines = [line.split() for line in log.read_text().splitlines()]
    return [parts[2] if name.startswith("linear") else parts[0] for parts in lines if not (skip_json and "--json" in parts)]


def test_intent_step_fetches_each_distinct_source_once_when_one_jira_ticket_is_named_by_url_and_by_bare_key(tmp_path):
    linear_keys = [f"ABC-{n}" for n in range(1, 6)]
    tickets = {key: _linear_ticket(key) for key in linear_keys}
    tickets["PAY-7"] = {"tracker": "jira", "text": "## Jira Card: PAY-7 - Card form\n\nBody."}
    env = _make_intent_stubs(tmp_path, tickets)
    refs = [["jira", "PAY-7"], *[["linear", key] for key in linear_keys], ["unknown", "PAY-7"]]
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of(refs), runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    assert _logged_keys(tmp_path, "jira-called.log") == ["PAY-7"]
    assert sorted(_logged_keys(tmp_path, "linear-called.log", skip_json=True)) == linear_keys
    assert len(list(intent_dir.glob("ticket-*.md"))) == 6


def test_intent_step_fetches_all_forty_tickets_of_a_release_pr_with_no_cap(tmp_path):
    keys = [f"REL-{n}" for n in range(1, 41)]
    env = _make_intent_stubs(tmp_path, {key: _linear_ticket(key) for key in keys})
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of([["linear", key] for key in keys]), runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    assert sorted(p.name for p in intent_dir.glob("ticket-*.md")) == sorted(f"ticket-{key}.md" for key in keys)


def test_intent_step_runs_four_fetches_at_a_time(tmp_path):
    keys = [f"ABC-{n}" for n in range(1, 9)]
    tickets = {key: _linear_ticket(key) for key in keys}
    env = _make_intent_stubs(tmp_path, tickets, delays={key: 1 for key in keys})
    in_flight_log = _enable_in_flight_probe(tmp_path, 4, len(keys))
    result, _ = _intent_run(tmp_path, env, _manifest_of([["linear", key] for key in keys]))
    assert result.returncode == 0, result.stderr

    # Counted, not timed: under load a pool of four took up to
    # 7 s, close to the serial 8 s. A serial pool peaks at 1,
    # and an unbounded one passes 4 during the 1 s delay.
    counts = [int(line) for line in in_flight_log.read_text().split()]
    assert max(counts) == 4, counts


def test_intent_step_reports_partial_context_when_a_429_repeats_on_its_one_retry(tmp_path):
    tickets = {"ABC-1": _linear_ticket("ABC-1")}
    env = _make_intent_stubs(tmp_path, tickets, errors={"ABC-1": "HTTP 429 Too Many Requests"})
    result, _ = _intent_run(tmp_path, env, _manifest_of([["linear", "ABC-1"]]), runner=_run_in_process)
    assert result.returncode == PARTIAL_INTENT_EXIT
    assert "ABC-1" in result.stderr
    assert "429" in result.stderr
    assert _logged_keys(tmp_path, "linear-called.log") == ["ABC-1", "ABC-1"]


@pytest.mark.parametrize("message", [
    "",
    "unexpected response from tracker",
    "HTTP 401 Unauthorized",
    "Issue does not exist or you do not have permission to see it.",
    "Issue XYZ-9 not found",
])
def test_intent_step_retries_an_unrecognized_fetch_failure_and_preserves_other_tickets(tmp_path, message):
    tickets = {key: _linear_ticket(key) for key in ("ABC-1", "ABC-2")}
    env = _make_intent_stubs(tmp_path, tickets, errors={"ABC-1": message})
    manifest = _manifest_of([["linear", "ABC-1"], ["linear", "ABC-2"]])

    result, intent_dir = _intent_run(tmp_path, env, manifest, runner=_run_in_process)

    assert result.returncode == PARTIAL_INTENT_EXIT, result.stderr
    assert sorted(_logged_keys(tmp_path, "linear-called.log")) == ["ABC-1", "ABC-1", "ABC-2"]
    assert (intent_dir / "ticket-ABC-2.md").exists()
    assert not (intent_dir / BROKEN_REFS).exists()
    [failure] = _failed_sources(intent_dir)
    assert failure["ref"] == "ABC-1"
    assert (message or "without a diagnostic") in failure["error"]


def test_intent_step_asks_only_linear_for_a_bare_key_linear_finds(tmp_path):
    env = _make_intent_stubs(tmp_path, {"ABC-12": _linear_ticket("ABC-12")})
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of([["unknown", "ABC-12"]]), runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    assert (intent_dir / "ticket-ABC-12.md").exists()
    assert not (tmp_path / "jira-called.log").exists()


def test_intent_step_uppercases_a_lowercase_bare_key_and_fetches_it_from_linear(tmp_path):
    env = _make_intent_stubs(tmp_path, {"ABC-12": _linear_ticket("ABC-12")})
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of([["unknown", "abc-12"]]), runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    assert "Body of ABC-12." in (intent_dir / "ticket-ABC-12.md").read_text()
    assert _logged_keys(tmp_path, "linear-called.log", skip_json=True) == ["ABC-12"]


def test_intent_step_keeps_the_jira_ticket_when_linear_misses_a_bare_key_and_jira_finds_it(tmp_path):
    tickets = {"PAY-7": {"tracker": "jira", "text": "## Jira Card: PAY-7 - Card form\n\nBody of PAY-7."}}
    env = _make_intent_stubs(tmp_path, tickets)
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of([["unknown", "PAY-7"]]), runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    assert "Body of PAY-7." in (intent_dir / "ticket-PAY-7.md").read_text()
    assert _logged_keys(tmp_path, "linear-called.log", skip_json=True) == ["PAY-7"]
    assert _logged_keys(tmp_path, "jira-called.log") == ["PAY-7"]


def test_intent_step_names_the_missing_jira_url_when_linear_misses(tmp_path):
    env = _make_intent_stubs(tmp_path, {})
    env.pop("JIRA_URL")
    result, _ = _intent_run(tmp_path, env, _manifest_of([["unknown", "ABC-12"]]), runner=_run_in_process)
    assert result.returncode == PARTIAL_INTENT_EXIT
    assert "ABC-12" in result.stderr
    assert "JIRA_URL" in result.stderr


def test_intent_step_counts_a_bare_key_as_not_found_when_linear_and_jira_both_answer_not_found(tmp_path):
    env = _make_intent_stubs(tmp_path, {})
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of([["unknown", "ABC-12"]]), runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    assert not (intent_dir / "ticket-ABC-12.md").exists()
    assert "ABC-12 not found" in result.stderr
    assert _logged_keys(tmp_path, "linear-called.log", skip_json=True) == ["ABC-12"]
    assert _logged_keys(tmp_path, "jira-called.log") == ["ABC-12"]


def test_intent_step_reports_partial_context_when_linear_misses_and_jira_fails(tmp_path):
    env = _make_intent_stubs(tmp_path, {}, jira_errors={"ABC-12": "HTTP 503 Service Unavailable"})
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of([["unknown", "ABC-12"]]), runner=_run_in_process)
    assert result.returncode == PARTIAL_INTENT_EXIT
    assert "ABC-12" in result.stderr
    assert not (intent_dir / "ticket-ABC-12.md").exists()


def test_intent_step_reports_partial_context_when_linear_misses_and_jira_times_out(tmp_path):
    env = _make_intent_stubs(tmp_path, {}, delays={"ABC-12": 5})
    linear = tmp_path / "bin" / "linear"
    write_shell_stub(linear, '#!/bin/bash\necho "Issue ABC-12 not found" >&2\nexit 1\n')
    result, _ = _intent_run(tmp_path, env, _manifest_of([["unknown", "ABC-12"]]), "--timeout", "0.5")
    assert result.returncode == PARTIAL_INTENT_EXIT
    assert "ABC-12" in result.stderr
    assert "timed out" in result.stderr


BROKEN_REFS = "broken-refs.md"


def test_intent_step_counts_a_linked_ref_that_a_tracker_answers_not_found_for_as_no_ticket_and_writes_one_pt_br_recommended_finding(tmp_path):
    tickets = {LINEAR_TICKET: _linear_ticket(LINEAR_TICKET)}
    env = _make_intent_stubs(tmp_path, tickets, jira_errors={"PAY-99": "HTTP 404 Not Found"})
    commentable = tmp_path / "commentable-lines.txt"
    commentable.write_text("src/app.py:3\nsrc/app.py:4\n", encoding="utf-8")
    manifest = _manifest_of([["linear", LINEAR_TICKET], ["jira", "PAY-99"]])
    result, intent_dir = _intent_run(tmp_path, env, manifest, "--commentable-lines", str(commentable), runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    assert (intent_dir / f"ticket-{LINEAR_TICKET}.md").exists()
    assert not (intent_dir / "ticket-PAY-99.md").exists()
    finding = (intent_dir / BROKEN_REFS).read_text(encoding="utf-8")
    assert finding.count("**🟡 [Recommended]**") == 1
    assert "PAY-99" in finding
    assert "não encontrei ou não tenho acesso" in finding.lower()
    assert "src/app.py:3" in finding and "src/app.py:4" not in finding
    assert "PR como um todo" in finding
    assert _logged_keys(tmp_path, "jira-called.log") == ["PAY-99"]


def test_intent_step_recognizes_linear_not_found_even_when_the_ticket_number_matches_an_http_error(tmp_path):
    diagnostic = "\x1b[31mFailed to view issue: Issue not found: ABC-503\x1b[0m"
    env = _make_intent_stubs(tmp_path, {}, errors={"ABC-503": diagnostic})
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of([["linear", "ABC-503"]]), runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    assert "ABC-503" in (intent_dir / BROKEN_REFS).read_text(encoding="utf-8")
    assert _logged_keys(tmp_path, "linear-called.log") == ["ABC-503"]


def test_intent_step_reports_missing_jira_credentials_for_a_named_jira_ticket(tmp_path):
    env = _make_intent_stubs(tmp_path, {})
    env.pop("JIRA_API_TOKEN")
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of([["jira", "PAY-99"]]))
    assert result.returncode == PARTIAL_INTENT_EXIT
    assert "PAY-99" in result.stderr
    assert "JIRA_API_TOKEN" in result.stderr
    assert not (intent_dir / BROKEN_REFS).exists()
    assert not (tmp_path / "jira-called.log").exists()


def test_broken_ref_entry_body_passes_the_finding_body_checker_with_tag_suggestion_and_trade_off_in_pt_br(tmp_path):
    env = _make_intent_stubs(tmp_path, {}, jira_errors={"PAY-99": "HTTP 404 Not Found"})
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of([["jira", "PAY-99"]]))
    assert result.returncode == 0, result.stderr
    entry = (intent_dir / BROKEN_REFS).read_text(encoding="utf-8").splitlines()
    anchor_index = next(i for i, line in enumerate(entry) if line.startswith("Anchor:"))
    body = "\n".join(entry[anchor_index + 1:]).strip()
    findings_file = tmp_path / "findings.json"
    findings_file.write_text(json.dumps([{"path": "none", "line": None, "body": body}]), encoding="utf-8")
    checked = subprocess.run(
        [sys.executable, str(CHECKER), "--findings-json", str(findings_file)],
        capture_output=True, text=True,
    )
    assert checked.returncode == 0, checked.stdout
    assert "**Sugestão**" in body
    assert "**Trade-off de não fazer**" in body


def test_help_says_intent_dir_needs_a_manifest_or_the_follow_ups_only_flag(tmp_path):
    result = _run_in_process("", _env(tmp_path), "--help")
    assert result.returncode == 0
    assert "needs --manifest or --follow-ups-only" in " ".join(result.stdout.split())


def test_intent_step_writes_no_finding_when_only_a_stack_parent_ticket_or_a_jira_epic_is_not_found(tmp_path):
    tickets = {
        JIRA_PARENT_TICKET: {
            "tracker": "jira",
            "text": f"## Jira Card: {JIRA_PARENT_TICKET} - Card form\n\n**Epic**: {JIRA_EPIC} - Payments overhaul",
        },
    }
    env = _make_intent_stubs(tmp_path, tickets, jira_errors={JIRA_EPIC: "HTTP 404 Not Found"})
    manifest = _manifest_of([])
    manifest["parents"] = [{"title": "Add card form", "body": "Parent.", "tickets": [["jira", JIRA_PARENT_TICKET], ["jira", "PAY-98"]]}]
    result, intent_dir = _intent_run(tmp_path, env, manifest, runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    assert (intent_dir / f"ticket-{JIRA_PARENT_TICKET}.md").exists()
    assert not (intent_dir / BROKEN_REFS).exists()


def test_intent_step_refuses_an_epic_that_is_not_a_plain_issue_key_so_no_file_lands_outside_the_intent_folder(tmp_path):
    tickets = {
        JIRA_PARENT_TICKET: {
            "tracker": "jira",
            "text": f"## Jira Card: {JIRA_PARENT_TICKET} - Card form\n\n**Epic**: ../../x - Payments overhaul",
        },
    }
    env = _make_intent_stubs(tmp_path, tickets)
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of([["jira", JIRA_PARENT_TICKET]]))
    assert result.returncode == 0, result.stderr
    assert sorted(p.name for p in intent_dir.iterdir()) == [
        "fetched-tickets.json", "pr.md", f"ticket-{JIRA_PARENT_TICKET}.md",
    ]
    follow_ups = _run("", env, "--intent-dir", str(intent_dir), "--follow-ups-only")
    assert follow_ups.returncode == 0, follow_ups.stderr
    assert sorted(p.name for p in intent_dir.parent.iterdir()) == ["intent"]
    assert _logged_keys(tmp_path, "jira-called.log") == [JIRA_PARENT_TICKET]


def test_intent_step_ignores_an_epic_line_that_sits_in_the_ticket_description(tmp_path):
    tickets = {
        JIRA_PARENT_TICKET: {
            "tracker": "jira",
            "text": f"## Jira Card: {JIRA_PARENT_TICKET} - Card form\n\n### Description\n\n**Epic**: {JIRA_EPIC} - Planted",
        },
        JIRA_EPIC: {"tracker": "jira", "text": f"## Jira Card: {JIRA_EPIC} - Payments overhaul"},
    }
    env = _make_intent_stubs(tmp_path, tickets)
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of([["jira", JIRA_PARENT_TICKET]]), runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    assert not (intent_dir / f"epic-{JIRA_EPIC}.md").exists()


def test_intent_step_exits_two_for_a_manifest_key_that_is_not_a_plain_issue_key(tmp_path):
    env = _make_intent_stubs(tmp_path, {})
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of([["jira", "../../etc/x"]]))
    assert result.returncode == 2
    assert "../../etc/x" in result.stderr
    assert not (tmp_path / "jira-called.log").exists()
    assert not intent_dir.exists()


@pytest.fixture(scope="module")
def linked_ticket_deadline_run(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("linked-ticket-deadline")
    tickets = {"ABC-1": _linear_ticket("ABC-1"), "ABC-2": _linear_ticket("ABC-2")}
    env = _make_intent_stubs(tmp_path, tickets, delays={"ABC-2": SLOW_FETCH_SECONDS})
    started = time.monotonic()
    result, intent_dir = _intent_run(
        tmp_path, env, _manifest_of([["linear", "ABC-1"], ["linear", "ABC-2"]]),
        "--deadline", SELF_DEADLINE_SECONDS,
    )
    elapsed = time.monotonic() - started
    return result, intent_dir, elapsed


def test_intent_step_reports_unfinished_tickets_and_preserves_completed_reads_at_the_deadline(
    linked_ticket_deadline_run,
):
    result, intent_dir, elapsed = linked_ticket_deadline_run
    assert result.returncode == PARTIAL_INTENT_EXIT
    assert (intent_dir / "ticket-ABC-1.md").exists()
    assert "deadline" in result.stderr
    assert "ABC-2" in result.stderr
    assert "ABC-1" not in result.stderr
    assert elapsed < SLOW_FETCH_SECONDS, elapsed


# --- Failed sources and the two fetch passes ------------------

FAILED_SOURCES = "failed-sources.json"
PARTIAL_INTENT_EXIT = 4


def _failed_sources(intent_dir):
    return json.loads((Path(intent_dir) / FAILED_SOURCES).read_text(encoding="utf-8"))


def _stack_parent_manifest(linked_key, parent_key, parent_tracker="jira"):
    manifest = _manifest_of([["linear", linked_key]])
    manifest["parents"] = [{"title": "Add card form", "body": "Parent.", "tickets": [[parent_tracker, parent_key]]}]
    return manifest


def test_intent_step_exits_four_and_records_the_stack_parent_when_only_its_ticket_fetch_fails(tmp_path):
    tickets = {LINEAR_TICKET: _linear_ticket(LINEAR_TICKET)}
    env = _make_intent_stubs(tmp_path, tickets, jira_errors={JIRA_PARENT_TICKET: "HTTP 503 Service Unavailable"})
    result, intent_dir = _intent_run(tmp_path, env, _stack_parent_manifest(LINEAR_TICKET, JIRA_PARENT_TICKET))
    assert result.returncode == PARTIAL_INTENT_EXIT, result.stderr
    assert JIRA_PARENT_TICKET in result.stderr
    assert (intent_dir / f"ticket-{LINEAR_TICKET}.md").exists()
    assert (intent_dir / "pr.md").exists()
    [failure] = _failed_sources(intent_dir)
    assert failure["role"] == "stack parent"
    assert failure["ref"] == JIRA_PARENT_TICKET
    assert "503" in failure["error"]


def test_intent_step_records_failed_linked_ticket_and_preserves_the_parent_ticket(tmp_path):
    tickets = {JIRA_PARENT_TICKET: {"tracker": "jira", "text": f"## Jira Card: {JIRA_PARENT_TICKET} - Card form"}}
    env = _make_intent_stubs(tmp_path, tickets, errors={LINEAR_TICKET: "HTTP 503 Service Unavailable"})
    manifest = _stack_parent_manifest(LINEAR_TICKET, JIRA_PARENT_TICKET)
    result, intent_dir = _intent_run(tmp_path, env, manifest)
    assert result.returncode == PARTIAL_INTENT_EXIT, result.stderr
    assert (intent_dir / f"ticket-{JIRA_PARENT_TICKET}.md").exists()
    [failure] = _failed_sources(intent_dir)
    assert failure["role"] == "linked ticket"
    assert failure["ref"] == LINEAR_TICKET
    assert "503" in failure["error"]


def test_intent_step_records_the_linked_ticket_with_the_deadline_error_when_the_self_deadline_passes_on_it(
    linked_ticket_deadline_run,
):
    result, intent_dir, _ = linked_ticket_deadline_run
    assert result.returncode == PARTIAL_INTENT_EXIT, result.stderr
    [failure] = _failed_sources(intent_dir)
    assert failure["role"] == "linked ticket"
    assert failure["ref"] == "ABC-2"
    assert "deadline" in failure["error"]


def test_intent_step_exits_four_and_records_the_stack_parent_when_only_its_ticket_is_unfinished_at_the_self_deadline(tmp_path):
    tickets = {LINEAR_TICKET: _linear_ticket(LINEAR_TICKET), JIRA_PARENT_TICKET: _linear_ticket(JIRA_PARENT_TICKET)}
    env = _make_intent_stubs(tmp_path, tickets, delays={JIRA_PARENT_TICKET: SLOW_FETCH_SECONDS})
    result, intent_dir = _intent_run(
        tmp_path, env, _stack_parent_manifest(LINEAR_TICKET, JIRA_PARENT_TICKET),
        "--deadline", SELF_DEADLINE_SECONDS,
    )
    assert result.returncode == PARTIAL_INTENT_EXIT, result.stderr
    assert (intent_dir / "pr.md").exists()
    assert (intent_dir / f"ticket-{LINEAR_TICKET}.md").exists()
    assert not (intent_dir / f"ticket-{JIRA_PARENT_TICKET}.md").exists()
    [failure] = _failed_sources(intent_dir)
    assert failure["role"] == "stack parent"
    assert failure["ref"] == JIRA_PARENT_TICKET
    assert "deadline" in failure["error"]


def test_intent_step_writes_no_failed_sources_file_when_every_fetch_succeeds(tmp_path):
    env = _make_intent_stubs(tmp_path, {LINEAR_TICKET: _linear_ticket(LINEAR_TICKET)})
    result, intent_dir = _intent_run(tmp_path, env, _manifest_of([["linear", LINEAR_TICKET]]), runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    assert not (intent_dir / FAILED_SOURCES).exists()


def _follow_ups_run(env, intent_dir, *, runner=_run):
    return runner("", env, "--intent-dir", str(intent_dir), "--follow-ups-only")


def test_first_pass_fetches_tickets_and_stack_parents_but_no_linear_project_or_jira_epic(tmp_path):
    env = _make_intent_stubs(tmp_path, STACKED_TICKETS)
    result, intent_dir = _intent_run(tmp_path, env, STACKED_MANIFEST, runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    names = sorted(p.name for p in intent_dir.glob("*.md"))
    assert f"ticket-{LINEAR_TICKET}.md" in names
    assert f"ticket-{JIRA_PARENT_TICKET}.md" in names
    assert not [n for n in names if n.startswith(("project-", "epic-"))]
    assert not any("--json" in line for line in (tmp_path / "linear-called.log").read_text().splitlines())
    assert _logged_keys(tmp_path, "jira-called.log") == [JIRA_PARENT_TICKET]


def test_follow_ups_pass_fetches_only_the_project_and_epic_of_the_tickets_already_in_the_intent_dir(tmp_path):
    env = _make_intent_stubs(tmp_path, STACKED_TICKETS)
    _, intent_dir = _intent_run(tmp_path, env, STACKED_MANIFEST)
    before = {p.name: p.read_text() for p in intent_dir.glob("ticket-*.md")}
    (tmp_path / "linear-called.log").unlink()
    (tmp_path / "jira-called.log").unlink()
    result = _follow_ups_run(env, intent_dir)
    assert result.returncode == 0, result.stderr
    text = _all_intent_text(intent_dir)
    for expected in (LINEAR_PROJECT, "Make checkout shorter.", "Payments overhaul", "Replace the old gateway."):
        assert expected in text, expected
    assert _logged_keys(tmp_path, "jira-called.log") == [JIRA_EPIC]
    assert _logged_keys(tmp_path, "linear-called.log") == [LINEAR_TICKET]
    assert before == {p.name: p.read_text() for p in intent_dir.glob("ticket-*.md")}


def test_follow_ups_pass_records_the_failed_project_and_preserves_the_epic(tmp_path):
    env = _make_intent_stubs(tmp_path, STACKED_TICKETS)
    _, intent_dir = _intent_run(tmp_path, env, STACKED_MANIFEST)
    (tmp_path / "data" / f"{LINEAR_TICKET}.err").write_text("HTTP 503 Service Unavailable", encoding="utf-8")
    result = _follow_ups_run(env, intent_dir)
    assert result.returncode == PARTIAL_INTENT_EXIT
    assert (intent_dir / f"epic-{JIRA_EPIC}.md").exists()
    assert LINEAR_TICKET in result.stderr
    [failure] = _failed_sources(intent_dir)
    assert failure["role"] == "follow-up"
    assert LINEAR_TICKET in failure["ref"]
    assert "503" in failure["error"]


def test_follow_ups_pass_appends_any_reads_still_in_progress_at_the_deadline(tmp_path):
    env = _make_intent_stubs(tmp_path, STACKED_TICKETS, jira_errors={JIRA_PARENT_TICKET: "HTTP 503 Service Unavailable"})
    _, intent_dir = _intent_run(tmp_path, env, STACKED_MANIFEST)
    (tmp_path / "data" / f"{LINEAR_TICKET}.slow").write_text(str(SLOW_FETCH_SECONDS), encoding="utf-8")
    result = _run("", env, "--intent-dir", str(intent_dir), "--follow-ups-only", "--deadline", SELF_DEADLINE_SECONDS)
    assert result.returncode == PARTIAL_INTENT_EXIT, result.stderr
    roles = [(f["role"], f["ref"]) for f in _failed_sources(intent_dir)]
    assert roles == [("stack parent", JIRA_PARENT_TICKET), ("follow-up", f"project of {LINEAR_TICKET}")]
    assert "deadline" in _failed_sources(intent_dir)[1]["error"]


@pytest.mark.parametrize("reply", [
    "invalid JSON",
    '{"project": false}',
    '{"project": {"name": 42}}',
    '{"project": {"description": []}}',
])
def test_follow_ups_pass_retries_a_malformed_project_reply_and_preserves_the_epic(tmp_path, reply):
    env = _make_intent_stubs(tmp_path, STACKED_TICKETS)
    _, intent_dir = _intent_run(tmp_path, env, STACKED_MANIFEST, runner=_run_in_process)
    (tmp_path / "data" / f"{LINEAR_TICKET}.json").write_text(reply, encoding="utf-8")

    result = _follow_ups_run(env, intent_dir, runner=_run_in_process)

    assert result.returncode == PARTIAL_INTENT_EXIT, result.stderr
    assert _logged_keys(tmp_path, "linear-called.log") == [LINEAR_TICKET] * 3
    assert (intent_dir / f"epic-{JIRA_EPIC}.md").exists()
    assert "unreadable Linear JSON" in _failed_sources(intent_dir)[0]["error"]


def test_follow_ups_pass_keeps_the_stack_parent_failure_the_first_pass_recorded(tmp_path):
    tickets = {LINEAR_TICKET: _linear_ticket(LINEAR_TICKET)}
    env = _make_intent_stubs(tmp_path, tickets, jira_errors={JIRA_PARENT_TICKET: "HTTP 503 Service Unavailable"})
    _, intent_dir = _intent_run(tmp_path, env, _stack_parent_manifest(LINEAR_TICKET, JIRA_PARENT_TICKET), runner=_run_in_process)
    result = _follow_ups_run(env, intent_dir, runner=_run_in_process)
    assert result.returncode == 0, result.stderr
    assert [f["ref"] for f in _failed_sources(intent_dir)] == [JIRA_PARENT_TICKET]


def test_follow_ups_pass_exits_two_when_the_intent_dir_holds_no_first_pass(tmp_path):
    env = _make_intent_stubs(tmp_path, {})
    result = _follow_ups_run(env, tmp_path / "work" / "intent")
    assert result.returncode == 2
    assert "first pass" in result.stderr


