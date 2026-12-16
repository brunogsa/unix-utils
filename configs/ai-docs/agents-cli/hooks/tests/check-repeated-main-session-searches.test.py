import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

HOOKS_DIR = Path(__file__).resolve().parent.parent
GUARD = HOOKS_DIR / "check-repeated-main-session-searches.py"
SHIM = HOOKS_DIR / "check-repeated-main-session-searches.sh"
LEGACY_ALIAS = HOOKS_DIR / "claude-explore-mandate-hook.sh"
ALLOWED = 0
BLOCKED = 2
SEARCH_LIMIT = 6
STALE_STAMP_AGE_SECONDS = 7200


def search_payload(session_id, **fields):
    return json.dumps({"session_id": session_id, "tool_name": "Grep", "hook_event_name": "PreToolUse", **fields})


def reset_payload(session_id):
    return json.dumps({"session_id": session_id, "tool_name": "Agent", "hook_event_name": "PostToolUse"})


@pytest.fixture
def sandbox(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    temp_root = tmp_path / "tmp"
    temp_root.mkdir()
    return {"home": home, "tmpdir": temp_root, "state_dir": temp_root / "claude-explore-mandate"}


@pytest.fixture
def hook(sandbox):
    def run(stdin, args=(), argv=None, tmpdir=None):
        env = with_coverage_collector_variables({
            "PATH": os.environ["PATH"],
            "HOME": str(sandbox["home"]),
            "LANG": "C.UTF-8",
            "TMPDIR": str(tmpdir or sandbox["tmpdir"]),
        })
        return subprocess.run(
            [*(argv or [sys.executable, str(GUARD)]), *args],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=30,
            cwd=str(sandbox["tmpdir"]),
            env=env,
        )

    return run


def search(hook, session_id, **fields):
    return hook(search_payload(session_id, **fields)).returncode


def fill_to_limit(hook, session_id, **fields):
    return [search(hook, session_id, **fields) for _ in range(SEARCH_LIMIT)]


class TestSearchBudget:
    def test_allows_the_first_search_of_a_session(self, hook):
        assert search(hook, "first-search") == ALLOWED

    def test_allows_every_search_up_to_the_limit(self, hook):
        assert fill_to_limit(hook, "up-to-limit") == [ALLOWED] * SEARCH_LIMIT

    def test_denies_the_search_past_the_limit_naming_the_count_and_the_explore_dispatch(self, hook):
        fill_to_limit(hook, "past-limit")

        result = hook(search_payload("past-limit"))

        assert result.returncode == BLOCKED
        assert f"Explore mandate: {SEARCH_LIMIT + 1} Grep/Glob calls" in result.stderr
        assert "agent(subAgent=Explore, title=<what you are hunting for>)" in result.stderr
        assert f"the next {SEARCH_LIMIT} searches go through" in result.stderr

    def test_allows_the_next_search_after_a_denial_cleared_the_counter(self, hook):
        fill_to_limit(hook, "deny-clears")
        search(hook, "deny-clears")

        assert search(hook, "deny-clears") == ALLOWED

    def test_allows_a_search_again_once_an_agent_dispatch_reset_the_counter(self, hook):
        fill_to_limit(hook, "agent-resets")
        hook(reset_payload("agent-resets"), args=["--reset"])

        assert search(hook, "agent-resets") == ALLOWED

    def test_does_not_spend_one_sessions_budget_on_another_sessions_searches(self, hook):
        fill_to_limit(hook, "session-a")

        assert search(hook, "session-b") == ALLOWED

    def test_allows_a_search_when_every_earlier_stamp_fell_out_of_the_ten_minute_window(self, hook, sandbox):
        sandbox["state_dir"].mkdir()
        old_stamp = int(time.time()) - STALE_STAMP_AGE_SECONDS
        (sandbox["state_dir"] / "stale-stamps.log").write_text(f"{old_stamp}\n" * (SEARCH_LIMIT + 1))

        assert search(hook, "stale-stamps") == ALLOWED

    def test_keeps_only_the_recent_stamps_plus_this_search_in_the_counter_file(self, hook, sandbox):
        sandbox["state_dir"].mkdir()
        counter = sandbox["state_dir"] / "pruned.log"
        recent_stamp = int(time.time()) - 30
        counter.write_text(f"{recent_stamp - STALE_STAMP_AGE_SECONDS}\n{recent_stamp}\n")

        search(hook, "pruned")

        lines = counter.read_text().splitlines()
        assert lines[0] == str(recent_stamp)
        assert len(lines) == 2


class TestWhoIsCounted:
    def test_never_denies_a_search_dispatched_from_inside_a_subagent(self, hook):
        results = [search(hook, "subagent-exempt", agent_id="ag_1", agent_type="Explore") for _ in range(SEARCH_LIMIT * 2)]

        assert results == [ALLOWED] * (SEARCH_LIMIT * 2)

    def test_denies_past_the_limit_in_a_main_session_started_with_the_agent_flag(self, hook):
        fill_to_limit(hook, "agent-flag-main", agent_type="security-reviewer")

        assert search(hook, "agent-flag-main", agent_type="security-reviewer") == BLOCKED

    def test_allows_every_search_when_the_payload_names_no_session(self, hook):
        results = [hook(json.dumps({"tool_name": "Grep"})).returncode for _ in range(SEARCH_LIMIT * 2)]

        assert results == [ALLOWED] * (SEARCH_LIMIT * 2)


class TestFailingOpen:
    def test_allows_a_traversal_session_id_and_keeps_its_counter_inside_the_state_dir(self, hook, sandbox):
        assert search(hook, "../../escape") == ALLOWED
        escaped = [path for path in sandbox["tmpdir"].parent.rglob("*escape*") if sandbox["state_dir"] not in path.parents]
        assert escaped == []
        assert (sandbox["state_dir"] / "....escape.log").is_file()

    @pytest.mark.parametrize("stdin", ["{not-valid-json", "[1, 2]", ""], ids=["malformed", "not an object", "empty"])
    def test_allows_a_search_whose_stdin_is_no_json_object(self, hook, stdin):
        assert hook(stdin).returncode == ALLOWED

    def test_allows_every_search_when_the_state_dir_cannot_be_created(self, hook, tmp_path):
        blocked_root = tmp_path / "not-a-dir"
        blocked_root.write_text("a file where the temp dir should be\n")

        results = [hook(search_payload("unwritable"), tmpdir=blocked_root).returncode for _ in range(SEARCH_LIMIT + 2)]

        assert results == [ALLOWED] * (SEARCH_LIMIT + 2)


class TestLegacyShellRegistrations:
    @pytest.mark.parametrize("entry", [SHIM, LEGACY_ALIAS])
    def test_denies_the_search_past_the_limit_through_a_legacy_name(self, hook, entry):
        argv = ["bash", str(entry)]
        for _ in range(SEARCH_LIMIT):
            hook(search_payload("legacy-deny"), argv=argv)

        result = hook(search_payload("legacy-deny"), argv=argv)

        assert result.returncode == BLOCKED
        assert "Explore mandate:" in result.stderr

    def test_forwards_the_reset_flag_through_the_shim(self, hook):
        fill_to_limit(hook, "legacy-reset")
        hook(reset_payload("legacy-reset"), argv=["bash", str(SHIM)], args=["--reset"])

        assert search(hook, "legacy-reset") == ALLOWED

    # Claude Code blocks only on exit 2, so a guard crash
    # (python exits 1) must still block the call.
    def test_blocks_when_the_python_guard_crashes(self, hook, tmp_path):
        shim = tmp_path / SHIM.name
        shim.write_text(SHIM.read_text(encoding="utf-8"), encoding="utf-8")
        (tmp_path / GUARD.name).write_text("raise RuntimeError('state file vanished mid-read')\n", encoding="utf-8")

        result = hook(search_payload("crash"), argv=["bash", str(shim)])

        assert result.returncode == BLOCKED
        assert "state file vanished mid-read" in result.stderr
