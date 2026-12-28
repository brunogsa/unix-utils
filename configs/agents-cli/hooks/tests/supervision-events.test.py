import json
import os
import subprocess
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from lib.supervision.decision import (
    Action, Cause, Channel, Client, Decision, Event, EventKind, GoalStatus, Owner, State, decide,
)
from lib.supervision.events import Owners, Source, parse_event


ROOT = Path(__file__).resolve().parents[2]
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


def snapshot_details(client):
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
    owners = replace(registration(client), original=original, state=state, unit=TASK,
                     turn_id=TURN, channel=Channel.STOP_REPLY)
    return owners, original, state


def snapshot(client):
    owners, _, _ = snapshot_details(client)
    return owners


@dataclass(frozen=True)
class ObservedEvent:
    decision: Decision
    event: Event
    state: State
    unit: str | None


def observed_event(raw, owners):
    result = parse_event(raw, owners)
    assert result.event is not None
    assert result.state is not None
    return ObservedEvent(result.decision, result.event, result.state, result.unit)


def hook_input(client, name):
    raw: dict[str, str | bool | list[dict[str, str]]] = {
        "hook_event_name": name, "session_id": SESSION, "cwd": CHECKOUT,
        "transcript_path": "/work/logs/orders.jsonl",
    }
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


def loop_reply(path, *flags):
    result = subprocess.run([sys.executable, str(LOOP), *flags, str(path)], check=True,
                            capture_output=True, text=True)
    return json.loads(result.stdout)


@pytest.fixture
def task_file(tmp_path):
    attempts = [{"task": TASK, "result": "fail", "signature": failure}
                for failure in ("invalid invoice", "missing order")]
    state = {"phase": "tasks", "tasks": [{"id": TASK, "status": "pending", "depends_on": []}],
             "attempts": attempts}
    path = tmp_path / "implement.json"
    path.write_text(json.dumps(state))
    return path


@pytest.fixture
def retry(task_file):
    verdict = loop_reply(task_file)
    assert verdict["action"] == "retry"
    assert verdict["task"] == TASK
    assert "attempt 2 of 4" in verdict["reason"]
    return verdict


def test_reports_retry_eligibility_without_starting_task_five(client, retry, task_file):
    eligible = loop_reply(task_file, "--eligible-set")
    assert eligible["tasks"] == [TASK]
    owners, _, initial = snapshot_details(client)
    state = replace(initial, is_authorized=None, is_eligible=TASK in eligible["tasks"])
    owners = replace(owners, verdict=retry, state=state)
    result = observed_event(stop(client), owners)
    assert result.decision == Decision(Action.HOLD, "is_authorized_unknown")
    assert result.unit == TASK
    assert result.state.is_eligible is True
    assert result.state.is_authorized is None
    assert result.event.kind is EventKind.STOP


def test_keeps_task_five_paused_despite_a_retry_after_attempt_two_of_four(client, retry):
    owners, _, initial = snapshot_details(client)
    paused = replace(initial, goal=GoalStatus.PAUSED, is_eligible=None)
    result = observed_event(stop(client), replace(owners, state=paused, verdict=retry))
    assert result.decision == GOAL_PAUSED
    assert result.state.is_eligible is None
    assert result.state.goal is GoalStatus.PAUSED
    assert result.unit == TASK


@pytest.mark.parametrize(("dependency", "expected_readback"), [
    ("pending", (["4"], Decision(Action.HOLD, "ineligible"))),
    ("done", ([TASK], Decision(Action.HOLD, "probe_only"))),
])
def test_retry_preserves_the_dependency_readback_for_task_five(
    client, task_file, retry, dependency, expected_readback,
):
    eligible_tasks, expected = expected_readback
    batch = json.loads(task_file.read_text())
    batch["tasks"][0]["depends_on"] = ["4"]
    batch["tasks"].insert(0, {"id": "4", "status": dependency, "depends_on": []})
    task_file.write_text(json.dumps(batch))
    verdict = loop_reply(task_file)
    assert verdict == retry
    readback = loop_reply(task_file, "--eligible-set")
    assert readback["tasks"] == eligible_tasks
    owners, _, initial = snapshot_details(client)
    state = replace(initial, is_eligible=TASK in readback["tasks"])
    result = observed_event(stop(client), replace(owners, state=state, verdict=verdict))
    assert result.decision == expected
    assert result.state.is_eligible is state.is_eligible


def test_retry_without_dependency_readback_keeps_eligibility_unknown_for_downstream_checks(client, retry):
    owners, _, initial = snapshot_details(client)
    state = replace(initial, is_eligible=None)
    result = observed_event(stop(client), replace(owners, state=state, verdict=retry))
    expected = Decision(Action.HOLD, "is_eligible_unknown")
    assert result.decision == expected
    assert result.state.is_eligible is None
    assert decide(result.event, result.state) == expected


def test_batch_budget_exhaustion_applies_to_task_five_with_an_empty_verdict_task(client, task_file):
    batch = json.loads(task_file.read_text())
    batch["attempts"].extend({"task": TASK, "result": "fail", "signature": failure}
                             for failure in ("invalid currency", "missing email"))
    batch["gate_dispatches"] = 2
    task_file.write_text(json.dumps(batch))
    verdict = loop_reply(task_file)
    assert verdict["action"] == "halt-budget"
    assert verdict["task"] == ""
    assert loop_reply(task_file, "--budget")["exhausted"] is True
    owners = snapshot(client)
    result = observed_event(stop(client), replace(owners, verdict=verdict))
    assert result.decision == Decision(Action.HOLD, "budget_exhausted")
    assert result.state.has_budget is False
    assert result.unit == TASK


@pytest.mark.parametrize("code", ["cyber_policy", "cyberPolicy"])
def test_reports_a_policy_failure_separately_even_with_work_eligible(code, retry):
    owners = replace(snapshot(Client.CODEX), source=Source.TERMINAL, verdict=retry)
    result = observed_event(terminal(code), owners)
    assert result.decision == POLICY
    assert result.state.has_policy_stop is True
    assert result.state.is_eligible is True
    assert result.event.cause is Cause.POLICY
    assert result.event.channel is None


@pytest.mark.parametrize(("client", "source", "raw"), [
    (Client.CLAUDE, Source.HOOK, dict(hook_input(Client.CLAUDE, "StopFailure"),
                                     error="server_error", error_details="Service unavailable")),
    (Client.CODEX, Source.TERMINAL, terminal("internalServerError")),
    (Client.CODEX, Source.TERMINAL, terminal({"httpConnectionFailed": {"httpStatusCode": 503}})),
])
def test_leaves_terminal_codex_errors_and_failed_claude_turns_without_an_extra_prompt(
    client, source, raw,
):
    result = observed_event(raw, replace(snapshot(client), source=source))
    assert result.decision == FAILURE
    assert result.event.kind is EventKind.TURN_FAILURE
    assert result.event.channel is None
    assert result.event.operation is None
    assert result.event.can_repeat is None
    assert result.event.cause is Cause.UNKNOWN
    assert result.state.has_policy_stop is False


def test_structured_codex_failure_preserves_a_policy_veto():
    owners, _, initial = snapshot_details(Client.CODEX)
    blocked = replace(initial, has_policy_stop=True)
    raw = terminal({"httpConnectionFailed": {"httpStatusCode": 503}})
    result = observed_event(raw, replace(owners, source=Source.TERMINAL, state=blocked))
    assert result.decision == POLICY
    assert result.event.channel is None
    assert result.state.has_policy_stop is True


@pytest.mark.parametrize("field", [
    "is_current", "is_authorized", "is_eligible", "has_budget", "is_paused", "is_cancelled",
    "is_complete", "is_interrupted", "has_policy_stop", "has_denial", "is_typing",
    "has_queued_input", "has_question", "has_pending_consent", "has_workers", "is_compacting",
    "is_waiting_for_resources", "has_scheduled_continuation", "has_native_retry",
    "has_safe_effects", "has_checkpoint",
])
def test_identifies_each_missing_owner_signal_even_if_the_hook_claims_clearance(client, field):
    owners, _, initial = snapshot_details(client)
    missing = replace(initial, **{field: None})
    raw = {**stop(client), field: getattr(initial, field)}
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
    owners, _, initial = snapshot_details(client)
    raw = dict(stop(client), goal="absent", step="forged", is_current=True,
               has_policy_stop=False, is_interrupted=False)
    supplied_state = replace(initial, **changes)
    result = observed_event(raw, replace(owners, state=supplied_state))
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
    owners, _, initial = snapshot_details(client)
    result = parse_event(stop(client), replace(owners, state=replace(initial, **{field: value})))
    assert result.decision.action is Action.HOLD
    assert field in result.decision.reason


@pytest.mark.parametrize("field", ["repository", "session", "run", "instance", "client"])
def test_rejects_a_current_owner_that_differs_from_the_original_run(client, field):
    owners, original, initial = snapshot_details(client)
    other = Client.CODEX if client is Client.CLAUDE else Client.CLAUDE
    moved = replace(original, **{field: other if field == "client" else "another"})
    result = parse_event(stop(client), replace(owners, state=replace(initial, owner=moved)))
    assert result.decision == Decision(Action.HOLD, "owner_mismatch")


@pytest.mark.parametrize("field", ["session", "instance", "run", "repository"])
def test_matching_blank_identifiers_cannot_prove_ownership(client, field):
    owners, original, initial = snapshot_details(client)
    blank = replace(original, **{field: "  "})
    result = parse_event(stop(client), replace(owners, original=blank,
                                               state=replace(initial, owner=blank)))
    assert result.decision.action is Action.HOLD
    assert field in result.decision.reason


@pytest.mark.parametrize(("changes", "expected"), [
    ({"original": None}, OWNER_GAP),
    ({"channel": None}, Decision(Action.HOLD, "stop_reply_required")),
    ({"channel": Channel.LIVE_OWNER}, Decision(Action.HOLD, "stop_reply_required")),
    ({"verdict": {"task": "6", "action": "retry", "reason": "failed"}}, Decision(Action.HOLD, "unit_mismatch")),
    ({"verdict": {"task": TASK, "action": "stuck", "reason": "blocked"}}, Decision(Action.HOLD, "ineligible")),
    ({"verdict": {"task": "", "action": "halt-budget", "reason": "exhausted"}},
     Decision(Action.HOLD, "budget_exhausted")),
])
def test_rejects_missing_ownership_reply_and_conflicting_task_verdicts(client, changes, expected):
    result = parse_event(stop(client), replace(snapshot(client), **changes))
    assert result.decision == expected


@pytest.mark.parametrize(("goal", "expected"), [
    (GoalStatus.ACTIVE, Decision(Action.DEFER, "native_goal")),
    (GoalStatus.STATUS_UNKNOWN, Decision(Action.DEFER, "native_goal")),
    (GoalStatus.PAUSED, GOAL_PAUSED),
    (GoalStatus.COMPLETED, Decision(Action.REPORT, "goal_completed")),
])
def test_native_goal_retains_its_status_without_an_implementation_task(client, goal, expected):
    owners, _, initial = snapshot_details(client)
    state = replace(initial, goal=goal, is_eligible=None, has_budget=None)
    result = observed_event(stop(client), replace(owners, unit=None, state=state))
    assert result.decision == expected
    assert result.unit is None
    assert result.state.goal is goal
    assert result.state.is_eligible is None
    assert result.state.has_budget is None


@pytest.mark.parametrize("goal", [GoalStatus.ACTIVE, GoalStatus.ABSENT])
@pytest.mark.parametrize("action", ["retry", "stuck"])
@pytest.mark.parametrize("task", ["", "6"])
def test_task_scoped_verdicts_require_the_exact_unit_even_under_a_native_goal(client, goal, action, task):
    owners, _, initial = snapshot_details(client)
    verdict = {"task": task, "action": action, "reason": "failed"}
    result = parse_event(stop(client), replace(owners, state=replace(initial, goal=goal), verdict=verdict))
    assert result.decision == Decision(Action.HOLD, "unit_mismatch")


def test_active_goal_with_a_task_verdict_still_requires_an_implementation_unit(client, retry):
    owners, _, initial = snapshot_details(client)
    state = replace(initial, goal=GoalStatus.ACTIVE)
    result = parse_event(stop(client), replace(owners, unit=None, state=state, verdict=retry))
    assert result.decision == Decision(Action.HOLD, "unit_unknown")


@pytest.mark.parametrize(("current", "expected"), [
    (False, Decision(Action.HOLD, "stale_event")),
    (None, Decision(Action.HOLD, "is_current_unknown")),
])
@pytest.mark.parametrize("goal", [GoalStatus.ACTIVE, GoalStatus.COMPLETED])
def test_goal_deferral_and_completion_require_a_current_event(client, current, expected, goal):
    owners, _, initial = snapshot_details(client)
    state = replace(initial, goal=goal, is_current=current)
    result = parse_event(stop(client), replace(owners, state=state))
    assert result.decision == expected


@pytest.mark.parametrize(("current", "expected"), [
    (True, POLICY),
    (False, Decision(Action.HOLD, "stale_event")),
    (None, Decision(Action.HOLD, "is_current_unknown")),
])
@pytest.mark.parametrize(("client", "source", "raw"), [
    (Client.CODEX, Source.TERMINAL, terminal("cyberPolicy")),
    (Client.CLAUDE, Source.HOOK, dict(hook_input(Client.CLAUDE, "StopFailure"), error="cyber_policy")),
])
def test_only_current_failures_can_add_a_policy_stop(client, source, raw, current, expected):
    owners, _, initial = snapshot_details(client)
    state = replace(initial, is_current=current)
    result = observed_event(raw, replace(owners, state=state, source=source))
    assert result.decision == expected
    assert result.state.has_policy_stop is (current is True)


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
    result = observed_event(dict(stop(client), last_assistant_message=None), owners)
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
    result = observed_event(raw, snapshot(client))
    assert result.decision == Decision(Action.HOLD, "interrupted")
    assert result.state.is_interrupted is True


@pytest.mark.parametrize("details", [
    {"source": "user", "reason": "stop", "via": "terminal"},
    {"source": "session", "reason": "rewind", "via": "client"},
    {"source": "system", "reason": "other"},
    {"source": "system", "reason": "permission_denied"},
])
def test_claude_interrupt_preserves_the_observed_denial_and_stop(details):
    raw = {**hook_input(Client.CLAUDE, "Interrupt"), **details}
    result = observed_event(raw, snapshot(Client.CLAUDE))
    denied = details["reason"] == "permission_denied"
    assert result.decision == Decision(Action.HOLD, "denied" if denied else "interrupted")
    assert result.state.is_interrupted is True
    assert result.state.has_denial is denied


@pytest.mark.parametrize(("details", "field"), [
    ({"reason": "stop"}, "source"),
    ({"source": "user"}, "reason"),
    ({"source": "unknown", "reason": "stop"}, "source"),
    ({"source": [], "reason": "stop"}, "source"),
    ({"source": "user", "reason": "cancel"}, "reason"),
    ({"source": "user", "reason": False}, "reason"),
    ({"source": "session", "reason": "other", "via": None}, "via"),
    ({"source": "session", "reason": "other", "via": "shell"}, "via"),
])
def test_invalid_claude_interrupt_fields_cannot_establish_an_interruption(details, field):
    raw = {**hook_input(Client.CLAUDE, "Interrupt"), **details}
    result = parse_event(raw, snapshot(Client.CLAUDE))
    assert result.decision.action is Action.HOLD
    assert field in result.decision.reason
    assert result.event is None
    assert result.state is None


def test_resume_keeps_a_paused_goal_and_original_owner(client):
    owners, _, initial = snapshot_details(client)
    raw = dict(hook_input(client, "SessionStart"), source="resume", goal="absent")
    result = observed_event(raw, replace(owners, state=replace(initial, goal=GoalStatus.PAUSED)))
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
