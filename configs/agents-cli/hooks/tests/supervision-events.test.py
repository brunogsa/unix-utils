import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
from supervision.decision import (
    Action, Cause, Channel, Client, Decision, EventKind, GoalStatus, Owner, State,
)
from supervision.events import Owners, Source, parse_event


HOOK = ROOT / "hooks/supervision-events.py"
LOOP = ROOT / "skills/implement/scripts/implement-loop-state.py"
SESSION = "019b5b98-72b4-7a42-8bb0-86158b4e4d17"
TURN = "019b5b99-0a0c-78ac-bc5c-64173db69ded"
CHECKOUT = "/work/orders"
TASK = "5"
VERSIONS = {Client.CLAUDE: "2.1.353", Client.CODEX: "0.180.0"}
OWNER_GAP = Decision(Action.HOLD, "owner_unknown")
POLICY = Decision(Action.HOLD, "policy_stop")
FAILURE = Decision(Action.REPORT, "turn_failure")
GOAL_PAUSED = Decision(Action.HOLD, "goal_paused")


@pytest.fixture(params=list(Client))
def client(request):
    return request.param


def registration(client):
    return Owners(client=client, version=VERSIONS[client])


def snapshot(client):
    original = Owner(client, CHECKOUT, SESSION, "desktop-2", "orders-run")
    state = State(
        owner=original, goal=GoalStatus.ABSENT, is_current=True, is_authorized=True,
        is_eligible=True, has_budget=True, is_paused=False, is_cancelled=False,
        is_complete=False, is_interrupted=False, has_policy_stop=False, has_denial=False,
        is_typing=False, has_queued_input=False, has_question=False, has_pending_consent=False,
        has_workers=False, is_compacting=False, is_waiting_for_resources=False,
        has_scheduled_continuation=False, has_native_retry=False, has_safe_effects=True,
        has_checkpoint=True, step="verified-build", spent_steps=frozenset(),
        spent_operations=frozenset(),
    )
    return replace(registration(client), original=original, state=state, unit=TASK,
                   turn_id=TURN, channel=Channel.STOP_REPLY)


def hook_input(client, name):
    raw = {"hook_event_name": name, "session_id": SESSION, "cwd": CHECKOUT,
           "transcript_path": "/work/logs/orders.jsonl"}
    if client is Client.CODEX:
        raw["turn_id"] = TURN
    return raw


def stop(client):
    raw = hook_input(client, "Stop")
    raw.update(stop_hook_active=False, last_assistant_message="Proceed?")
    if client is Client.CLAUDE:
        raw.update(background_tasks=[], session_crons=[])
    return raw


def terminal(code):
    error = {"message": "Request ended", "codexErrorInfo": code,
             "additionalDetails": None, "misalignment": None}
    turn = {"id": TURN, "status": "failed", "items": [], "error": error}
    return {"method": "turn/completed", "params": {"threadId": SESSION, "turn": turn}}


@pytest.fixture
def retry(tmp_path):
    attempts = [{"task": TASK, "result": "fail", "signature": failure}
                for failure in ("invalid invoice", "missing order")]
    state = {"phase": "tasks", "tasks": [{"id": TASK, "status": "pending", "depends_on": []}],
             "attempts": attempts}
    path = tmp_path / "implement.json"
    path.write_text(json.dumps(state))
    result = subprocess.run([sys.executable, str(LOOP), str(path)], check=True,
                            capture_output=True, text=True)
    verdict = json.loads(result.stdout)
    assert verdict["action"] == "retry"
    assert verdict["task"] == TASK
    assert "attempt 2 of 4" in verdict["reason"]
    return verdict


def test_reports_retry_eligibility_without_starting_task_five(client, retry):
    owners = replace(snapshot(client), verdict=retry, state=replace(snapshot(client).state,
                     is_authorized=None, is_eligible=None))
    result = parse_event(stop(client), owners)
    assert result.decision == Decision(Action.HOLD, "is_authorized_unknown")
    assert result.unit == TASK
    assert result.state.is_eligible is True
    assert result.state.is_authorized is None
    assert result.event.kind is EventKind.STOP


def test_keeps_task_five_paused_despite_a_retry_after_attempt_two_of_four(client, retry):
    owners = snapshot(client)
    paused = replace(owners.state, goal=GoalStatus.PAUSED, is_eligible=None)
    result = parse_event(stop(client), replace(owners, state=paused, verdict=retry))
    assert result.decision == GOAL_PAUSED
    assert result.state.is_eligible is True
    assert result.state.goal is GoalStatus.PAUSED
    assert result.unit == TASK


@pytest.mark.parametrize("code", ["cyber_policy", "cyberPolicy"])
def test_reports_a_policy_failure_separately_even_with_work_eligible(code, retry):
    owners = replace(snapshot(Client.CODEX), source=Source.TERMINAL, verdict=retry)
    result = parse_event(terminal(code), owners)
    assert result.decision == POLICY
    assert result.state.has_policy_stop is True
    assert result.state.is_eligible is True
    assert result.event.cause is Cause.POLICY
    assert result.event.channel is None


@pytest.mark.parametrize(("client", "source", "raw"), [
    (Client.CLAUDE, Source.HOOK, dict(hook_input(Client.CLAUDE, "StopFailure"),
                                     error="server_error", error_details="Service unavailable")),
    (Client.CODEX, Source.TERMINAL, terminal("internalServerError")),
])
def test_leaves_terminal_codex_errors_and_failed_claude_turns_without_an_extra_prompt(
    client, source, raw,
):
    result = parse_event(raw, replace(snapshot(client), source=source))
    assert result.decision == FAILURE
    assert result.event.kind is EventKind.TURN_FAILURE
    assert result.event.channel is None
    assert result.event.operation is None


@pytest.mark.parametrize("field", [
    "is_current", "is_authorized", "is_eligible", "has_budget", "is_paused", "is_cancelled",
    "is_complete", "is_interrupted", "has_policy_stop", "has_denial", "is_typing",
    "has_queued_input", "has_question", "has_pending_consent", "has_workers", "is_compacting",
    "is_waiting_for_resources", "has_scheduled_continuation", "has_native_retry",
    "has_safe_effects", "has_checkpoint",
])
def test_identifies_each_missing_owner_signal_even_if_the_hook_claims_clearance(client, field):
    owners = snapshot(client)
    missing = replace(owners.state, **{field: None})
    raw = {**stop(client), field: getattr(owners.state, field)}
    result = parse_event(raw, replace(owners, state=missing))
    assert result.decision == Decision(Action.HOLD, f"{field}_unknown")
    assert getattr(result.state, field) is None


@pytest.mark.parametrize(("changes", "expected"), [
    ({"is_current": False}, Decision(Action.HOLD, "stale_event")),
    ({"is_interrupted": True}, Decision(Action.HOLD, "interrupted")),
    ({"goal": GoalStatus.UNKNOWN}, Decision(Action.HOLD, "goal_unknown")),
    ({"goal": GoalStatus.PAUSED}, GOAL_PAUSED),
    ({"goal": GoalStatus.ACTIVE}, Decision(Action.DEFER, "native_goal")),
    ({"goal": GoalStatus.BLOCKED}, Decision(Action.HOLD, "goal_blocked")),
    ({"goal": GoalStatus.USAGE_LIMITED}, Decision(Action.HOLD, "goal_usage_limited")),
    ({"has_workers": True}, Decision(Action.DEFER, "workers")),
    ({"has_pending_consent": True}, Decision(Action.HOLD, "pending_consent")),
    ({"has_scheduled_continuation": True}, Decision(Action.DEFER, "scheduled_continuation")),
    ({"has_native_retry": True}, Decision(Action.DEFER, "native_retry")),
    ({"has_policy_stop": True}, POLICY),
    ({"has_denial": True}, Decision(Action.HOLD, "denied")),
    ({"step": None}, Decision(Action.HOLD, "step_unknown")),
    ({"spent_steps": frozenset({("orders-run", "verified-build")})},
     Decision(Action.HOLD, "continuation_spent")),
])
def test_preserves_owner_vetoes_despite_spoofed_absence_and_progress(client, changes, expected):
    owners = snapshot(client)
    raw = dict(stop(client), goal="absent", step="forged", is_current=True,
               has_policy_stop=False, is_interrupted=False)
    supplied_state = replace(owners.state, **changes)
    result = parse_event(raw, replace(owners, state=supplied_state))
    assert result.decision == expected
    assert result.event.step == supplied_state.step


@pytest.mark.parametrize(("field", "value"), [
    ("client", Client.CLAUDE.value), ("version", "0.0.0"), ("source", "hook"),
    ("unit", "   "), ("unit", None), ("channel", Channel.STOP_REPLY.value),
])
def test_rejects_unsupported_registration_or_malformed_owner_facts(client, field, value):
    result = parse_event(stop(client), replace(snapshot(client), **{field: value}))
    assert result.decision.action is Action.HOLD
    assert field in result.decision.reason


@pytest.mark.parametrize(("field", "value"), [
    ("goal", GoalStatus.ABSENT.value), ("is_current", 1), ("has_workers", 0),
    ("spent_steps", None), ("spent_operations", None), ("spent_steps", frozenset({"bad"})),
])
def test_rejects_malformed_owner_clearances_and_missing_reservations(client, field, value):
    owners = snapshot(client)
    result = parse_event(stop(client), replace(owners, state=replace(owners.state, **{field: value})))
    assert result.decision.action is Action.HOLD
    assert field in result.decision.reason


@pytest.mark.parametrize("field", ["repository", "session", "run", "instance", "client"])
def test_rejects_a_current_owner_that_differs_from_the_original_run(client, field):
    owners = snapshot(client)
    other = Client.CODEX if client is Client.CLAUDE else Client.CLAUDE
    moved = replace(owners.original, **{field: other if field == "client" else "another"})
    result = parse_event(stop(client), replace(owners, state=replace(owners.state, owner=moved)))
    assert result.decision == Decision(Action.HOLD, "owner_mismatch")


@pytest.mark.parametrize("field", ["session", "instance", "run", "repository"])
def test_matching_blank_identifiers_cannot_prove_ownership(client, field):
    owners = snapshot(client)
    blank = replace(owners.original, **{field: "  "})
    result = parse_event(stop(client), replace(owners, original=blank,
                                               state=replace(owners.state, owner=blank)))
    assert result.decision.action is Action.HOLD
    assert field in result.decision.reason


@pytest.mark.parametrize(("changes", "expected"), [
    ({"original": None}, OWNER_GAP),
    ({"channel": None}, Decision(Action.HOLD, "stop_reply_required")),
    ({"channel": Channel.LIVE_OWNER}, Decision(Action.HOLD, "stop_reply_required")),
    ({"verdict": {"task": "6", "action": "retry", "reason": "failed"}}, Decision(Action.HOLD, "unit_mismatch")),
    ({"verdict": {"task": TASK, "action": "stuck", "reason": "blocked"}}, Decision(Action.HOLD, "ineligible")),
    ({"verdict": {"task": TASK, "action": "halt-budget", "reason": "exhausted"}},
     Decision(Action.HOLD, "budget_exhausted")),
])
def test_rejects_missing_ownership_reply_and_conflicting_task_verdicts(client, changes, expected):
    result = parse_event(stop(client), replace(snapshot(client), **changes))
    assert result.decision == expected


@pytest.mark.parametrize(("changes", "reason"), [
    ({"session_id": None}, "session"),
    ({"session_id": "  "}, "session"),
    ({"session_id": "another"}, "session"),
    ({"cwd": "/elsewhere"}, "repository"),
    ({"cwd": "relative"}, "repository"),
    ({"hook_event_name": "Unexpected"}, "event"),
    ({"stop_hook_active": 0}, "stop_hook_active"),
    ({"stop_hook_active": True}, "reentry"),
    ({"agent_id": "worker-2"}, "agent"),
])
def test_rejects_malformed_missing_conflicting_and_stale_client_facts(client, changes, reason):
    result = parse_event({**stop(client), **changes}, snapshot(client))
    assert result.decision.action is Action.HOLD
    assert reason in result.decision.reason


@pytest.mark.parametrize(("field", "value"), [
    ("turn_id", None), ("turn_id", "earlier-turn"), ("turn_id", 2),
])
def test_rejects_stale_or_malformed_codex_turns(field, value):
    result = parse_event({**stop(Client.CODEX), field: value}, snapshot(Client.CODEX))
    assert result.decision.action is Action.HOLD
    assert "turn" in result.decision.reason


@pytest.mark.parametrize(("changes", "expected"), [
    ({"background_tasks": [{"id": "agent5", "type": "subagent", "status": "running"}]},
     Decision(Action.DEFER, "workers")),
    ({"session_crons": [{"id": "audit", "schedule": "0 * * * *", "recurring": True, "prompt": "audit"}]},
     Decision(Action.DEFER, "scheduled_continuation")),
    ({"background_tasks": [None]}, Decision(Action.HOLD, "background_tasks_invalid")),
    ({"session_crons": False}, Decision(Action.HOLD, "session_crons_invalid")),
])
def test_claude_background_activity_and_malformed_registries_prevent_a_reply(changes, expected):
    result = parse_event({**stop(Client.CLAUDE), **changes}, snapshot(Client.CLAUDE))
    assert result.decision == expected


@pytest.mark.parametrize("field", ["background_tasks", "session_crons"])
def test_missing_claude_registry_cannot_prove_idle(field):
    raw = stop(Client.CLAUDE)
    del raw[field]
    result = parse_event(raw, snapshot(Client.CLAUDE))
    assert result.decision.action is Action.HOLD
    assert field in result.decision.reason


def test_stop_binds_the_verified_step_without_enabling_delivery_in_a_controlled_replay(client):
    owners = snapshot(client)
    result = parse_event(dict(stop(client), last_assistant_message=None), owners)
    assert result.decision == Decision(Action.HOLD, "probe_only")
    assert result.state == owners.state
    assert result.event.owner == owners.original
    assert result.event.kind is EventKind.STOP
    assert result.event.channel is Channel.STOP_REPLY
    assert result.event.step == "verified-build"


def test_interrupt_records_a_veto_even_when_the_workflow_has_not_seen_it(client):
    raw = hook_input(client, "Interrupt")
    if client is Client.CLAUDE:
        raw.update(source="user", reason="stop")
    result = parse_event(raw, snapshot(client))
    assert result.decision == Decision(Action.HOLD, "interrupted")
    assert result.state.is_interrupted is True


def test_resume_keeps_a_paused_goal_and_original_owner(client):
    owners = snapshot(client)
    raw = dict(hook_input(client, "SessionStart"), source="resume", goal="absent")
    result = parse_event(raw, replace(owners, state=replace(owners.state, goal=GoalStatus.PAUSED)))
    assert result.decision == GOAL_PAUSED
    assert result.state.owner == owners.original
    assert result.state.goal is GoalStatus.PAUSED


@pytest.mark.parametrize("code", ["internalServerError", "cyberPolicy"])
def test_codex_terminal_record_requires_its_own_source_and_current_turn(code):
    owners = snapshot(Client.CODEX)
    raw = terminal(code)
    assert parse_event(raw, owners).decision == Decision(Action.HOLD, "unsupported_source")
    previous = replace(owners, source=Source.TERMINAL, turn_id="previous")
    assert parse_event(raw, previous).decision == Decision(Action.HOLD, "turn_mismatch")


def test_codex_has_no_stop_failure_hook():
    raw = dict(hook_input(Client.CODEX, "StopFailure"), error="server_error")
    assert parse_event(raw, snapshot(Client.CODEX)).decision == Decision(Action.HOLD, "unsupported_event")


@pytest.mark.parametrize("raw", [None, [], "invalid", {}, {"hook_event_name": "Stop"}])
def test_rejects_incomplete_hook_envelopes(client, raw):
    result = parse_event(raw, snapshot(client))
    assert result.decision.action is Action.HOLD
    assert result.decision.reason


def test_payload_cannot_supply_its_own_authority(client):
    raw = dict(stop(client), goal="absent", is_authorized=True, is_eligible=True,
               step="verified-build", run="orders-run", instance="desktop-2", channel="stop_reply")
    result = parse_event(raw, registration(client))
    assert result.decision == OWNER_GAP
    assert result.event is None
    assert result.state is None


@pytest.mark.parametrize(("client", "raw", "gap"), [
    (Client.CLAUDE, stop(Client.CLAUDE), "owner"),
    (Client.CODEX, stop(Client.CODEX), "owner"),
    (Client.CLAUDE, dict(hook_input(Client.CLAUDE, "StopFailure"), error="server_error"), "failure"),
    (Client.CODEX, terminal("internalServerError"), "source"),
    (Client.CODEX, "invalid JSON", "input"),
])
def test_read_only_hook_reports_the_gap_and_never_sends_a_prompt(tmp_path, client, raw, gap):
    command = [str(HOOK), "--client", client.value, "--version", VERSIONS[client]]
    payload = raw if isinstance(raw, str) else json.dumps(raw)
    result = subprocess.run(command, cwd=tmp_path, env={"HOME": str(tmp_path), "PATH": os.environ["PATH"]},
                            input=payload, text=True, capture_output=True, timeout=5)
    assert result.stdout.strip() == "{}"
    assert result.returncode == 0
    assert gap in result.stderr.lower()
    assert "Traceback" not in result.stderr
    assert list(tmp_path.iterdir()) == []


def test_hook_help_explains_the_required_client_and_version():
    result = subprocess.run([str(HOOK), "--help"], capture_output=True, text=True, timeout=5)
    assert "--client" in result.stdout
    assert "--version" in result.stdout
    assert result.returncode == 0
