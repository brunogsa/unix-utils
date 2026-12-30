from dataclasses import replace
import json
from pathlib import Path

from .activation import APPROVAL, STATE_ROOT
from .checkpoint import Intent, Outcome
from .decision import Cause, Channel, Client, Event, EventKind, GoalStatus, Owner, State
from .events import Owners


HOME = Path.home()


def workflow_path(owner):
    return HOME / f"implement_{owner.session}.json"


def is_new_run(owner):
    return owner == identity() and (HOME / "new-run").is_file()


def identity():
    data = json.loads((HOME / "identity").read_text())
    return Owner(**(data | {"client": Client(data["client"])}))


def read_owners(client, session):
    owner = identity()
    if owner.client != client or owner.session != session:
        return None
    facts = json.loads((HOME / "observations").read_text())
    changes = facts["initial"]
    if (HOME / "observed").exists():
        changes = changes | facts["later"]
        if changes.pop("revoke", False):
            (STATE_ROOT / APPROVAL).unlink(missing_ok=True)
    (HOME / "observed").touch()
    goal = GoalStatus(changes.pop("goal", GoalStatus.ABSENT))
    unit = changes.pop("unit", "5")
    channel = changes.pop("channel", Channel.STOP_REPLY)
    step = changes.pop("step", "checks-passed")
    state = State(
        owner=owner, goal=goal, is_current=True, is_authorized=True, is_eligible=True,
        has_budget=True, is_paused=False, is_cancelled=False, is_complete=False,
        is_interrupted=False, has_policy_stop=False, has_denial=False, is_typing=False,
        has_queued_input=False, has_question=False, has_pending_consent=False,
        has_workers=False, is_compacting=False, is_waiting_for_resources=False,
        has_scheduled_continuation=False, has_native_retry=False, has_safe_effects=True,
        has_checkpoint=True, step=step, spent_steps=frozenset(),
        spent_operations=frozenset(),
    )
    if changes.pop("foreign", False):
        changes["owner"] = replace(owner, instance="another-window")
    version = {"claude": "2.1.353", "codex": "0.180.0"}[owner.client]
    return Owners(client=owner.client, version=version, original=owner,
                  state=replace(state, **changes), unit=unit, turn_id="turn-5",
                  channel=Channel(channel) if channel else None)


def read_operation(owner, intent):
    path = HOME / "operation"
    if not path.exists() or owner != identity():
        return None
    facts = json.loads(path.read_text())
    return Event(owner, EventKind.OPERATION_FAILURE, Channel.LIVE_OWNER, "checks-passed",
                 operation=facts["operation"], cause=Cause(facts["cause"]),
                 can_repeat=facts["can_repeat"], is_within_deadline=facts["is_within_deadline"])


def read_confirmation(owner, intent):
    path = HOME / "verified"
    if not path.exists() or owner != identity():
        return None
    facts = json.loads(path.read_text())
    if facts["owner"] != json.loads((HOME / "identity").read_text()):
        return None
    return Outcome(Intent(**facts["intent"]), facts["step"], Path(facts["evidence"]))
