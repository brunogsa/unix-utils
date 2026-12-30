import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from supervision import activation, session
from supervision.checkpoint import CheckpointError, Intent
from supervision.decision import Client, GoalStatus, Owner, State
from supervision.events import Owners


@pytest.fixture
def owners(tmp_path, monkeypatch):
    root = tmp_path / "supervision"
    monkeypatch.setattr(activation, "STATE_ROOT", root)
    monkeypatch.setattr(session, "STATE_ROOT", root)
    revision = "a" * 40

    def installed(pin, *, publication_plan=False):
        return pin == (revision + "\n").encode()

    monkeypatch.setattr(activation, "_matches_installation", installed)
    assert activation.set_approval(revision=revision, activate=True)
    owner = Owner(Client.CODEX, "/work/shop", "session-3", "client-1", "publish-7")
    state = State(
        owner=owner, goal=GoalStatus.ABSENT, is_current=True, is_authorized=True, is_eligible=True,
        has_budget=True, is_paused=False, is_cancelled=False, is_complete=False,
        is_interrupted=False, has_policy_stop=False, has_denial=False, is_typing=False,
        has_queued_input=False, has_question=False, has_pending_consent=False,
        has_workers=False, is_compacting=False, is_waiting_for_resources=False,
        has_scheduled_continuation=False, has_native_retry=False, has_safe_effects=True,
        has_checkpoint=True, step=None, spent_steps=frozenset(), spent_operations=frozenset(),
    )
    return Owners(owner.client, "0.180.0", original=owner, state=state, unit="publish-orders")


def reopen(owners):
    assert owners.original is not None
    linked = session.linked_session(owners.client, owners.original.session)
    assert linked is not None
    return linked


def test_session_can_be_published_and_reopened(owners):
    owner = owners.original
    assert owner is not None
    assert session.linked_session(owner.client, owner.session) is None
    initial = session.start_session(owners)
    linked = reopen(owners)
    assert linked.read() == initial
    intent = Intent("publish-orders", "shop/orders", "create-pr")
    pending = linked.store.begin(intent=intent, expected_version=initial.version)
    published = linked.publish(pending)
    reopened = reopen(owners)
    assert reopened.owner == owner
    assert reopened.current == published.current
    assert reopened.read() == pending
    assert reopened.read().pending == {intent}


def test_session_cannot_be_started_twice(owners):
    initial = session.start_session(owners)
    with pytest.raises(CheckpointError, match="session_unavailable"):
        session.start_session(owners)
    assert reopen(owners).read() == initial


def test_session_rejects_stale_or_malformed_records(owners):
    initial = session.start_session(owners)
    linked = reopen(owners)
    pending = linked.store.begin(intent=Intent("publish-orders", "shop/orders", "create-pr"),
                                 expected_version=initial.version)
    with pytest.raises(CheckpointError, match="stale_version"):
        linked.read()
    linked.publish(pending)
    with pytest.raises(CheckpointError, match="session_changed"):
        linked.publish(pending)
    record = linked.folder / session.CURRENT
    record.write_text(json.dumps(linked.current | {"version": True}))
    with pytest.raises(CheckpointError, match="version_unknown"):
        session.linked_session(linked.owner.client, linked.owner.session)
