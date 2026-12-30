from dataclasses import asdict, dataclass, replace
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from uuid import uuid4

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/tests"))
from quality_metrics_support import head_of, make_changed_repo, make_repo
from supervision.activation import APPROVAL
from supervision.checkpoint import Checkpoint, Intent, Key, Need, Outcome, Unresolved
from supervision.decision import Action, Cause, Client, GoalStatus, Owner


ROOT = Path(__file__).resolve().parents[2]
HOOK = "supervise-execution.py"
CLAUDE_STOP = "run-session-stop-checks.py"
LOOP = "skills/implement/scripts/implement-loop-state.py"
REGISTRATIONS = {Client.CLAUDE: "settings.json", Client.CODEX: "codex/hooks.json"}
VERSIONS = {Client.CLAUDE: "2.1.353", Client.CODEX: "0.180.0"}
SESSION = "019b5b98-72b4-7a42-8bb0-86158b4e4d17"
TASK = "5"
STEP = "checks-passed"
FIRST = Intent("check-orders", "orders/5", "verify")
WRITE = Intent("publish-orders", "orders/5", "publish")
OTHER = Intent("send-invoice", "orders/6", "send")
BLOCK = "block"
MESSAGE = "systemMessage"
STOP = "Stop"


def private(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def save(path, value):
    path.write_text(json.dumps(value))
    path.chmod(0o600)


@pytest.fixture(scope="module")
def installations(tmp_path_factory):
    directory = tmp_path_factory.mktemp("execution")
    sources = [ROOT / LOOP, ROOT / "hooks" / HOOK, ROOT / "hooks" / CLAUDE_STOP,
               ROOT / "hooks/report-execution-state.py",
               ROOT / "hooks/check-unfinished-implement-units.py",
               *(ROOT / "hooks/lib").glob("*.py"), *(ROOT / "lib/supervision").glob("*.py"),
               *(ROOT / "lib/review").glob("*.py"), *(ROOT / "scripts/quality_metrics").glob("*.py"),
               *(ROOT / LOOP).parent.glob("_*.py")]
    files = {str(path.relative_to(ROOT.parents[1])): path.read_text() for path in sources}
    production = make_repo(directory, files)
    adapter = ROOT / "hooks/tests/supervision_replay.py"
    files[str((ROOT / "lib/supervision/live.py").relative_to(ROOT.parents[1]))] = adapter.read_text()
    return production, make_repo(directory / "controlled", files)


@pytest.fixture
def installation(installations, request):
    production, controlled = installations
    return production if getattr(request, "param", "") == "production" else controlled


@dataclass(frozen=True)
class Run:
    home: Path
    store: Checkpoint
    folder: Path
    state: Path
    installed: Path

    @property
    def owner(self):
        return self.store.owner

    def publish(self, **changes):
        snapshot = self.store.read()
        current = dict(owner=asdict(self.owner), version=snapshot.version, goal=GoalStatus.ABSENT,
                       unit=TASK, is_cancelled=False)
        save(self.folder / "current.json", current | changes)

    def observe(self, later=None, **initial):
        (self.home / "observed").unlink(missing_ok=True)
        save(self.home / "observations", dict(initial=initial, later=later or {}))

    def approve(self):
        path = self.store.root.parent / APPROVAL
        path.write_text(head_of(self.installed) + "\n")
        path.chmod(0o600)
        return path

    def confirm(self, intent, step):
        evidence = self.store.root / f"{step}.receipt"
        evidence.write_text("verified orders")
        evidence.chmod(0o600)
        pending = self.store.begin(intent=intent, expected_version=self.store.read().version)
        self.store.confirm(intent=intent, expected_version=pending.version, step=step, evidence=evidence)
        self.publish()

    def execute(self, argv, data):
        env = {"HOME": str(self.home), "PATH": os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1"}
        result = subprocess.run(argv, input=json.dumps(data), capture_output=True, text=True,
                                env=env, cwd=self.owner.repository, timeout=8)
        assert result.returncode == 0, result.stderr
        return json.loads(result.stdout or "{}")

    def stop(self, *, name=STOP, omit_session=False, **changes):
        payload = dict(hook_event_name=name, session_id=self.owner.session, cwd=self.owner.repository,
                       stop_hook_active=False, background_tasks=[], session_crons=[], turn_id="turn-5")
        if omit_session:
            payload.pop("session_id")
        commands = registered(self.owner.client, name)
        fallback = f"python3 ~/unix-utils/configs/agents-cli/hooks/{HOOK} --client {self.owner.client} --version {VERSIONS[self.owner.client]}"
        command = commands[0] if commands else fallback
        argv = [part.replace("~/", f"{self.home}/") for part in shlex.split(command)]
        assert argv[0] == "python3"
        assert Path(argv[1]).resolve().is_relative_to(self.installed)
        return self.execute(argv, payload | changes)

    def loop(self, action, intent=None, *, path=None, **changes):
        version = 0 if action == "start" else self.store.read().version
        request = dict(action=action, owner=asdict(self.owner), expected_version=version)
        if intent:
            request["intent"] = asdict(intent)
        script = self.installed / ROOT.relative_to(ROOT.parents[1]) / LOOP
        return self.execute([sys.executable, str(script), "--supervise", str(path or self.state)], request | changes)

    def failure(self, **changes):
        event = dict(operation=WRITE.operation, cause=Cause.TEMPORARY, can_repeat=True, is_within_deadline=True)
        save(self.home / "operation", event | changes)


def registered(client, name):
    settings = json.loads((ROOT / REGISTRATIONS[client]).read_text())
    script = CLAUDE_STOP if client == Client.CLAUDE and name == STOP else HOOK
    return [hook["command"] for group in settings["hooks"].get(name, [])
            for hook in group["hooks"] if script in hook.get("command", "")]


@pytest.fixture(params=list(Client))
def client(request):
    return request.param


@pytest.fixture
def run(tmp_path, client, installation):
    home = tmp_path.resolve()
    installed = home / "unix-utils"
    shutil.copytree(installation, installed)
    claude = private(home / ".claude")
    (claude / "hooks").symlink_to(installed / "configs/agents-cli/hooks", target_is_directory=True)
    owner = Owner(client, str(private(home / "orders")), SESSION, "desktop-1", "orders-run")
    save(home / "identity", asdict(owner))
    root = private(home / ".local/state/agent-cli/supervision")
    sessions = private(root / "sessions")
    folder = private(private(sessions / client) / owner.session)
    store = Checkpoint(private(root / "checkpoints"), owner)
    state = home / f"implement_{SESSION}.json"
    save(state, dict(version=4, session_id=owner.session, phase="tasks",
                     tasks=[dict(id=TASK, status="pending", depends_on=[])],
                     attempts=[dict(task=TASK, result="fail", signature="interrupted")]))
    replay = Run(home, store, folder, state, installed)
    replay.observe()
    return replay


@pytest.fixture
def ready(run):
    run.approve()
    run.store.start(is_new_run=True)
    run.confirm(FIRST, STEP)
    return run

def assert_hold(reply, reason):
    assert reason in reply.get(MESSAGE, "").lower().replace(" ", "_")
    assert set(reply) == {MESSAGE}


def assert_one_prompt(replies):
    assert [item.get("decision") for item in replies] == [BLOCK, None]
    assert replies[0]["reason"].strip()
    assert_hold(replies[1], "continuation_spent")


@pytest.fixture
def unlinked(run):
    run.approve()
    return run, str(uuid4())


@pytest.fixture
def unit_file(unlinked):
    _, session = unlinked
    created = []

    def create(suffix, phase):
        path = Path(f"/tmp/implement_{session}{suffix}.json")
        with open(path, "x", opener=lambda name, flags: os.open(name, flags, 0o600)) as stream:
            created.append(path)
            json.dump(dict(phase=phase, pr_label="private-label"), stream)
        return path

    yield create
    for path in created:
        path.unlink(missing_ok=True)


def supervision_files(run):
    root = run.store.root.parent
    return {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}


@pytest.mark.parametrize("client", [Client.CODEX])
@pytest.mark.parametrize("phase", ["tasks", "gates", "tails"])
@pytest.mark.parametrize("suffix", ["", "_pr12"], ids=["plain", "pull-request"])
def test_reports_an_unfinished_unlinked_codex_implementation_without_continuing(unlinked, unit_file, phase, suffix):
    run, session = unlinked
    path = unit_file(suffix, phase)
    original = path.read_bytes()
    before = supervision_files(run)

    reply = run.stop(session_id=session)

    assert set(reply) == {MESSAGE}
    assert "implement" in reply[MESSAGE].lower()
    assert all(value not in reply[MESSAGE] for value in (session, "private-label", str(run.home)))
    assert path.read_bytes() == original
    assert supervision_files(run) == before
    assert not (run.home / "observed").exists()
    assert len(registered(Client.CODEX, STOP)) == 1


@pytest.mark.parametrize("client", [Client.CODEX])
@pytest.mark.parametrize(("suffix", "phase"), [
    ("", "presented"), ("-other", "tasks"), ("_pr2-other", "gates"), ("_pr", "tails"),
    ("_pr3", "presented"),
])
def test_codex_ignores_completed_units_and_similar_session_names(unlinked, unit_file, suffix, phase):
    run, session = unlinked
    unit_file(suffix, phase)

    assert run.stop(session_id=session) == {}


@pytest.mark.parametrize("client", [Client.CODEX])
@pytest.mark.parametrize("unsafe", ["symlink", "public", "invalid-json"])
def test_codex_never_uses_untrusted_files_as_evidence_of_unfinished_work(unlinked, unit_file, unsafe):
    run, session = unlinked
    path = unit_file("", "tasks")
    if unsafe == "symlink":
        path.unlink()
        path.symlink_to(run.state)
    elif unsafe == "public":
        path.chmod(0o666)
    else:
        path.write_text("{")

    reply = run.stop(session_id=session)

    assert reply == {}


@pytest.mark.parametrize("client", [Client.CODEX])
def test_codex_never_expands_wildcards_in_a_session_name(unlinked, unit_file):
    run, session = unlinked
    unit_file("", "tasks")

    reply = run.stop(session_id=session[:-1] + "*")

    assert "decision" not in reply
    assert "implement" not in reply.get(MESSAGE, "").lower()
    assert session not in str(reply)


@pytest.mark.parametrize("client", [Client.CLAUDE])
def test_claude_reports_unlinked_work_once_through_its_existing_stop_gate(unlinked, unit_file):
    run, session = unlinked
    unit_file("", "tasks")

    reply = run.stop(session_id=session)

    assert set(reply) == {MESSAGE}
    assert reply[MESSAGE].count(session) == 1
    assert len(registered(Client.CLAUDE, STOP)) == 1


def open_claude_session(replay, session):
    settings = json.loads((ROOT / REGISTRATIONS[Client.CLAUDE]).read_text())
    command, = [
        hook["command"] for group in settings["hooks"]["SessionStart"]
        for hook in group["hooks"] if "report-execution-state.py" in hook.get("command", "")
    ]
    argv = [part.replace("~/", f"{replay.home}/") for part in shlex.split(command)]
    payload = dict(hook_event_name="SessionStart", source="startup", cwd=replay.owner.repository, session_id=session)
    return replay.execute(argv, payload)


@pytest.mark.parametrize("client", [Client.CLAUDE])
def test_unlinked_unfinished_main_claude_work_retains_a_bounded_failure_notice_on_startup(unlinked, unit_file):
    replay, session = unlinked
    path = unit_file("", "tasks")
    save(path, json.loads(replay.state.read_text()) | {"session_id": session, "pr_label": "private-label"})
    prior = path.read_bytes()
    detail = "private-invoice-details" * 200
    ignored = replay.stop(name="StopFailure", session_id=session, error="rate_limit", error_details=detail)
    assert "decision" not in ignored and "reason" not in ignored
    assert open_claude_session(replay, str(uuid4())) == {}
    reply = open_claude_session(replay, session)
    message = reply.get(MESSAGE, "")
    assert "rate_limit" in message.lower().replace(" ", "_")
    assert len(message) <= 1024
    assert message in reply["hookSpecificOutput"]["additionalContext"]
    assert all(value not in str(reply) for value in ("private-invoice", "private-label", session, str(path)))
    assert path.read_bytes() == prior
    assert not (replay.home / "observed").exists()
    assert len(registered(Client.CLAUDE, "StopFailure")) == 1


@pytest.mark.parametrize("client", [Client.CLAUDE])
@pytest.mark.parametrize("case", ["child", "other-chat", "finished", "wrong-owner"])
def test_child_and_unrelated_claude_failures_leave_no_startup_notice(unlinked, unit_file, case):
    replay, session = unlinked
    path = unit_file("", "presented" if case == "finished" else "tasks")
    owner = str(uuid4()) if case == "wrong-owner" else session
    save(path, json.loads(path.read_text()) | {"session_id": owner})
    recipient = str(uuid4()) if case == "other-chat" else session
    attributes = {"agent_id": "worker-7"} if case == "child" else {}
    before = supervision_files(replay)
    assert replay.stop(name="StopFailure", session_id=recipient, error="rate_limit", **attributes) == {}
    assert open_claude_session(replay, session) == {}
    assert supervision_files(replay) == before
    assert not (replay.home / "observed").exists()


def test_reports_a_missing_stop_session_without_reading_another_session(ready):
    before = supervision_files(ready)

    reply = ready.stop(omit_session=True)

    assert set(reply) == {MESSAGE}
    assert "session" in reply[MESSAGE].lower()
    assert all(value not in reply[MESSAGE] for value in (SESSION, ready.owner.run, str(ready.home)))
    assert not (ready.home / "observed").exists()
    assert supervision_files(ready) == before
    assert len(registered(ready.owner.client, STOP)) == 1


@pytest.mark.parametrize("change", [{"stop_hook_active": True}, {"agent_id": "worker-7"}])
def test_keeps_child_and_reentered_stops_silent_even_without_a_session(ready, change):
    assert ready.stop(omit_session=True, **change) == {}
    assert not (ready.home / "observed").exists()


@pytest.mark.parametrize("client", [Client.CODEX])
@pytest.mark.parametrize("change", [{"stop_hook_active": True}, {"agent_id": "worker-7"}])
def test_keeps_unlinked_codex_work_silent_during_child_and_reentered_stops(unlinked, unit_file, change):
    run, session = unlinked
    unit_file("", "tasks")

    assert run.stop(session_id=session, **change) == {}


def test_keeps_missing_session_stops_silent_before_approval(run):
    assert run.stop(omit_session=True) == {}


def test_continues_eligible_standalone_work_once_per_verified_step_across_resume(ready):
    initial = ready.stop()
    resumed = ready.stop()

    assert_one_prompt([initial, resumed])
    assert ready.store.read().spent_steps == {(ready.owner.run, STEP)}
    assert len(registered(ready.owner.client, STOP)) == 1
    current = json.loads((ready.folder / "current.json").read_text())
    assert current["version"] == ready.store.read().version
    assert current["is_cancelled"] is False


def test_a_new_verified_step_earns_one_continuation_while_old_charges_survive(ready):
    key = Key(Action.CONTINUE, STEP)
    ready.store.reserve(key=key, expected_version=ready.store.read().version)
    ready.confirm(OTHER, "orders-sent")
    ready.observe(step="orders-sent")

    replies = [ready.stop(), ready.stop()]

    assert_one_prompt(replies)
    assert ready.store.read().spent_steps == {(ready.owner.run, STEP), (ready.owner.run, "orders-sent")}


@pytest.mark.parametrize("completed", [True, False], ids=["completed", "ordinary"])
def test_keeps_completed_and_ordinary_sessions_idle(ready, completed):
    ready.observe(is_complete=True)
    ready.state.unlink()
    if completed:
        ready.publish(goal=GoalStatus.COMPLETED)
    else:
        (ready.folder / "current.json").unlink()
        ready.folder.rmdir()
    before = ready.store.read()

    reply = ready.stop()

    assert len(registered(ready.owner.client, STOP)) == 1
    assert reply == {}
    assert ready.store.read() == before


@pytest.mark.parametrize(("changes", "reason"), [
    ({"has_queued_input": True}, "queued_input"),
    ({"has_denial": True}, "denied"),
    ({"has_policy_stop": True}, "policy_stop"),
    ({"is_authorized": False}, "unauthorized"),
    ({"foreign": True}, "owner_mismatch"),
    ({"is_paused": True}, "paused"),
    ({"has_pending_consent": True}, "pending_consent"),
    ({"is_eligible": False}, "ineligible"),
])
def test_withdraws_continuation_when_input_permission_or_ownership_changes(ready, changes, reason):
    ready.observe(later=changes)

    response = ready.stop()

    assert_hold(response, reason)
    assert ready.store.read().spent_steps == {(ready.owner.run, STEP)}


@pytest.mark.parametrize("change", [
    {"phase": "halted"},
    {"gate_dispatches": 9},
    {"tasks": [{"id": TASK, "status": "blocked"}]},
    {"tasks": [{"id": TASK, "status": "pending", "depends_on": ["6"]}, {"id": "6", "status": "pending"}]},
])
def test_checks_the_current_task_and_dispatch_budget_even_with_a_ready_owner(ready, change):
    save(ready.state, json.loads(ready.state.read_text()) | change)
    before = ready.store.read()

    reply = ready.stop()

    assert reply.get(MESSAGE)
    assert "decision" not in reply
    assert ready.store.read() == before


def assert_workflow_held(ready, boundary):
    before = supervision_files(ready)
    workflow = ready.state.read_bytes()

    if boundary == STOP:
        reply = ready.stop()
        assert set(reply) == {MESSAGE}
        assert reply[MESSAGE].strip()
    else:
        reply = ready.loop("begin", WRITE)
        assert reply.get("action") in (Action.HOLD, Action.REPORT)
        assert reply["reason"].strip()
    assert supervision_files(ready) == before
    assert ready.state.read_bytes() == workflow


@pytest.mark.parametrize("boundary", [STOP, "begin"])
@pytest.mark.parametrize("session", ["another-window", None, ""], ids=["foreign", "null", "missing"])
def test_holds_when_the_workflow_session_is_absent_or_different_from_its_owner(ready, boundary, session):
    state = json.loads(ready.state.read_text())
    if session == "":
        del state["session_id"]
    else:
        state["session_id"] = session
    save(ready.state, state)

    assert_workflow_held(ready, boundary)


@pytest.fixture
def siblings(ready):
    state = json.loads(ready.state.read_text())
    state["tasks"] = [
        dict(id=TASK, status="blocked", depends_on=[]),
        dict(id="6", status="pending", depends_on=[TASK]),
        dict(id="7", status="pending", depends_on=[]),
    ]
    save(ready.state, state)
    return ready


def test_lets_an_eligible_independent_task_continue_once_while_a_sibling_is_blocked(siblings):
    siblings.publish(unit="7")
    siblings.observe(unit="7")

    replies = [siblings.stop(), siblings.stop()]

    assert_one_prompt(replies)
    assert siblings.store.read().spent_steps == {(siblings.owner.run, STEP)}


def test_records_intent_for_an_independent_task_while_a_sibling_is_blocked(siblings):
    siblings.publish(unit="7")
    siblings.observe(unit="7")
    intent = Intent("publish-inventory", "inventory/7", "publish")

    reply = siblings.loop("begin", intent)

    assert reply["action"] == "begun"
    assert siblings.store.read().pending == {intent}


@pytest.mark.parametrize("boundary", [STOP, "begin"])
@pytest.mark.parametrize("unit", [TASK, "6"], ids=["blocked", "dependent"])
def test_holds_the_blocked_task_and_its_dependent_even_when_other_work_is_ready(siblings, unit, boundary):
    siblings.publish(unit=unit)
    siblings.observe(unit=unit)

    assert_workflow_held(siblings, boundary)


@pytest.mark.parametrize("boundary", [STOP, "begin"])
@pytest.mark.parametrize("change", [
    pytest.param({"phase": "gates"}, id="outside-task-phase"),
    pytest.param({"gate_dispatches": 14}, id="budget-spent"),
    pytest.param({"tasks": [dict(id=TASK, status="in_progress")]}, id="running"),
    pytest.param({"tasks": [dict(id=TASK, status="pending")] * 2}, id="duplicate"),
    pytest.param({"attempts": [dict(task=TASK, result="blocked")]}, id="human-hold"),
])
def test_rejects_recovery_when_the_selected_task_lacks_dispatch_authority(ready, boundary, change):
    save(ready.state, json.loads(ready.state.read_text()) | change)

    assert_workflow_held(ready, boundary)


@pytest.mark.parametrize("goal_only", [True, False], ids=["goal-only", "goal-and-implementation"])
def test_defers_goal_only_and_nested_runs_to_the_same_native_owner(ready, goal_only):
    unit = None if goal_only else TASK
    if goal_only:
        ready.state.unlink()
    ready.publish(goal=GoalStatus.ACTIVE, unit=unit)
    ready.observe(goal=GoalStatus.ACTIVE, unit=unit)
    before = ready.store.read()

    reply = ready.stop()

    assert (ready.home / "observed").is_file()
    assert reply == {}
    assert ready.store.read() == before


@pytest.mark.parametrize("signal", ["is_current", "is_authorized", "has_budget", "is_paused", "is_cancelled",
                                    "is_typing", "has_queued_input", "has_pending_consent", "has_question",
                                    "has_workers", "has_native_retry", "has_scheduled_continuation"])
def test_reports_each_missing_client_signal_without_prompting(ready, signal):
    ready.observe(**{signal: None})
    before = ready.store.read()

    reply = ready.stop(**{signal: True, "owners": asdict(ready.owner)})

    assert_hold(reply, f"{signal}_unknown")
    assert ready.store.read() == before


@pytest.mark.parametrize("installation", ["production"], indirect=True)
def test_leaves_both_clients_waiting_when_no_safe_continuation_channel_exists(ready):
    before = ready.store.read()
    save(ready.folder / "owners.json", dict(owner=asdict(ready.owner), has_budget=True))

    reply = ready.stop(owner=asdict(ready.owner), is_authorized=True, is_current=True,
                       step=STEP, has_budget=True, goal=GoalStatus.ABSENT)

    assert "owner" in reply.get(MESSAGE, "").lower()
    assert set(reply) == {MESSAGE}
    assert ready.store.read() == before


def test_reports_an_unavailable_stop_reply_even_for_an_otherwise_eligible_run(ready):
    ready.observe(channel=None)
    before = ready.store.read()

    reply = ready.stop()

    assert_hold(reply, "stop_reply_required")
    assert ready.store.read() == before


@pytest.mark.parametrize("change", [
    {"session_id": "foreign-session"},
    {"cwd": "/orders/other"},
    {"stop_hook_active": None},
])
def test_reports_malformed_or_foreign_stops_without_recovering(ready, change):
    before = ready.store.read()

    reply = ready.stop(**change)

    if "session_id" in change:
        assert reply == {}
        assert len(registered(ready.owner.client, STOP)) == 1
    else:
        assert reply.get(MESSAGE)
        assert "decision" not in reply
    assert ready.store.read() == before


def test_preserves_stop_reentry_and_scheduled_wakes_without_doubling_native_recovery(ready):
    ready.observe(has_native_retry=True)
    before = ready.store.read()

    reentry = ready.stop(stop_hook_active=True)
    scheduled = ready.stop()

    assert (ready.home / "observed").is_file()
    assert [reentry, scheduled] == [{}, {}]
    assert ready.store.read() == before


@pytest.mark.parametrize("client", [Client.CLAUDE])
def test_failure_notifications_report_the_gap_without_starting_a_second_turn(ready):
    before = ready.store.read()

    reply = ready.stop(name="StopFailure", error="rate_limit")

    assert_hold(reply, "turn_failure")
    assert len(registered(Client.CLAUDE, "StopFailure")) == 1
    assert ready.store.read() == before


def test_keeps_recovery_inactive_before_approval_and_after_rollback(run):
    run.store.start(is_new_run=True)
    run.confirm(FIRST, STEP)
    script = run.installed / "configs/agents-cli/hooks" / HOOK
    revision = head_of(run.installed)
    approval = run.store.root.parent / APPROVAL
    before = run.stop()
    rejected = run.execute([sys.executable, str(script), "--activate", "0" * 40], {})
    activated = run.execute([sys.executable, str(script), "--activate", revision], {})
    content = approval.read_bytes() if approval.exists() else b""
    permissions = approval.stat().st_mode & 0o777 if approval.exists() else 0
    refused = run.execute([sys.executable, str(script), "--rollback", "0" * 40], {})
    after_refusal = approval.exists()
    rollback = run.execute([sys.executable, str(script), "--rollback", revision], {})
    after = run.stop()

    assert (content, permissions) == ((revision + "\n").encode(), 0o600)
    assert rejected.get("active") is False
    assert activated.get("active") is True
    assert refused.get("active") is True and after_refusal
    assert rollback.get("active") is False
    assert not approval.exists()
    assert before == after == {}
    assert not run.store.read().spent_steps


@pytest.mark.parametrize("path", ["lib/supervision/live.py", "hooks/" + HOOK])
def test_keeps_changed_execution_code_inactive_at_the_same_approved_commit(ready, path):
    source = ready.installed / "configs/agents-cli" / path
    source.write_text(source.read_text() + "\n")
    before = ready.store.read()

    reply = ready.stop()

    assert (reply, (ready.home / "observed").exists()) == ({}, False)
    approval = ready.execute([sys.executable, str(ready.installed / "configs/agents-cli/hooks" / HOOK),
                              "--activate", head_of(ready.installed)], {})
    assert approval.get("active") is False
    assert ready.store.read() == before
    assert len(registered(ready.owner.client, STOP)) == 1


def test_rechecks_approval_after_reservation_before_responding(ready):
    ready.observe(later={"revoke": True})

    reply = ready.stop()

    assert ready.store.read().spent_steps == {(ready.owner.run, STEP)}
    assert "decision" not in reply
    assert not (ready.store.root.parent / APPROVAL).exists()

@pytest.mark.parametrize("client", [Client.CODEX])
def test_starts_only_a_proven_new_run_with_a_linked_private_record(run):
    run.approve()
    (run.home / "new-run").touch()
    first = run.loop("start")
    duplicate = run.loop("start")

    assert first.get("action") == "started"
    assert first["version"] == 1
    assert duplicate["action"] == Action.HOLD
    assert run.store.read().version == 1
    link = run.folder / "current.json"
    assert link.stat().st_mode & 0o777 == 0o600
    assert json.loads(link.read_text()) == dict(owner=asdict(run.owner), unit=TASK, version=1,
                                                goal=GoalStatus.ABSENT, is_cancelled=False)


@pytest.mark.parametrize("client", [Client.CODEX])
def test_records_intent_before_action_and_advances_progress_only_after_verification(ready):
    started = ready.loop("begin", WRITE)
    recorded = ready.store.read()

    assert recorded.pending == {WRITE}
    assert started["action"] == "begun"
    assert started["version"] == recorded.version
    assert recorded.step == STEP
    assert json.loads((ready.folder / "current.json").read_text())["version"] == recorded.version


@pytest.fixture
def pending(ready):
    ready.store.begin(intent=WRITE, expected_version=ready.store.read().version)
    ready.publish()
    return ready


@pytest.fixture
def receipt(pending):
    evidence = pending.store.root / "publication.receipt"
    evidence.write_text("orders persisted")
    evidence.chmod(0o600)
    return dict(owner=asdict(pending.owner), intent=asdict(WRITE), step="published", evidence=str(evidence))


@pytest.mark.parametrize("client", [Client.CLAUDE])
def test_advances_only_the_intent_the_independent_reader_verified(pending, receipt):
    save(pending.home / "verified", receipt)
    prior = pending.store.read()

    confirmed = pending.loop("confirm", WRITE)

    result = pending.store.read()
    assert result.outcomes == (*prior.outcomes, Outcome(WRITE, "published", Path(receipt["evidence"])))
    assert result.step == "published" and not result.pending
    assert confirmed["action"] == "confirmed"
    assert confirmed["version"] == result.version


@pytest.mark.parametrize("client", [Client.CLAUDE])
@pytest.mark.parametrize("source", ["caller", "other-intent", "another-run"])
def test_withholds_progress_on_unverified_evidence_or_a_different_write(pending, receipt, source):
    if source == "other-intent":
        save(pending.home / "verified", receipt | {"intent": asdict(OTHER)})
    if source == "another-run":
        save(pending.home / "verified", receipt | {"owner": asdict(replace(pending.owner, run="earlier"))})
    before = pending.store.read()

    response = pending.loop("confirm", WRITE, step=receipt["step"], evidence=receipt["evidence"], success=True)

    assert response.get("action") == Action.HOLD
    assert response["reason"]
    assert pending.store.read() == before


@pytest.mark.parametrize("change", ["instance", "run", "state-file", "version"])
def test_rejects_a_previous_owner_or_foreign_workflow_at_the_same_session(ready, change):
    before = ready.store.read()
    other = ready.home / "implement_unrelated.json"
    shutil.copy(ready.state, other)
    options = {
        "instance": {"owner": asdict(replace(ready.owner, instance="older-window"))},
        "run": {"owner": asdict(replace(ready.owner, run="prior-run"))},
        "state-file": {"path": other},
        "version": {"expected_version": before.version - 1},
    }

    response = ready.loop("begin", WRITE, **options[change])

    assert response.get("action") == Action.HOLD
    assert response["reason"]
    assert ready.store.read() == before


def test_retries_a_confirmed_temporary_failure_once_and_reports_a_persistent_outage(pending):
    pending.failure()
    first = pending.loop("retry", WRITE)
    after = pending.store.read()
    repeated = pending.loop("retry", WRITE)
    stop = pending.stop()

    assert (first.get("action"), repeated.get("action")) == (Action.RETRY, Action.HOLD)
    assert after.spent_operations == {(pending.owner.run, WRITE.operation)}
    assert repeated["reason"] == "retry_spent"
    assert "decision" not in stop
    assert stop.get(MESSAGE)
    assert not pending.store.read().spent_steps


@pytest.mark.parametrize("client", [Client.CODEX])
@pytest.mark.parametrize(("change", "reason"), [
    ({"cause": Cause.UNKNOWN}, "unknown_cause"),
    ({"cause": Cause.PERMANENT}, "permanent_failure"),
    ({"can_repeat": False}, "unsafe_repeat"),
    ({"is_within_deadline": False}, "deadline_expired"),
    ({"operation": OTHER.operation}, "operation_mismatch"),
])
def test_requires_a_repeatable_temporary_failure_of_the_same_operation_inside_its_deadline(pending, change, reason):
    pending.failure(**change)

    response = pending.loop("retry", WRITE)

    assert (response.get("action"), response.get("reason")) == (Action.HOLD, reason)
    assert pending.store.read().pending == {WRITE}
    assert not pending.store.read().spent_operations


@pytest.mark.parametrize("mode", ["interrupted", "native", "denied"])
def test_refuses_a_second_attempt_after_interrupted_dispatch_or_native_retry(pending, mode):
    pending.failure()
    if mode == "interrupted":
        pending.store.reserve(key=Key(Action.RETRY, WRITE.operation), expected_version=pending.store.read().version)
        pending.publish()
    if mode == "native":
        pending.observe(has_native_retry=True)
    if mode == "denied":
        pending.observe(later={"has_denial": True})

    outcome = pending.loop("retry", WRITE)

    if mode == "native":
        assert (outcome.get("action"), outcome.get("reason")) == (Action.DEFER, "native_retry")
        assert not pending.store.read().spent_operations
    else:
        assert (outcome.get("action"), outcome.get("reason")) == (
            Action.HOLD, "retry_spent" if mode == "interrupted" else "denied",
        )
        assert pending.store.read().spent_operations == {(pending.owner.run, WRITE.operation)}


def test_leaves_unrelated_work_eligible_while_a_write_remains_uncertain(pending):
    pending.store.hold(intent=WRITE, expected_version=pending.store.read().version,
                       outcome=Unresolved.AMBIGUOUS, need=Need.READBACK)
    pending.publish()
    prior = pending.store.read()
    pending.failure()

    denied = pending.loop("retry", WRITE)
    independent = pending.loop("begin", OTHER)

    assert (denied.get("action"), independent.get("action")) == (Action.HOLD, "begun")
    assert pending.store.read().pending == {WRITE, OTHER}
    assert pending.store.read().needs == prior.needs
    assert not pending.store.read().spent_operations


def test_reentry_cannot_convert_an_unresolved_effect_into_another_prompt(pending):
    before = pending.store.read()

    reply = pending.stop()

    assert "decision" not in reply
    assert reply.get(MESSAGE)
    assert pending.store.read() == before


LINK_PATHS = (
    "hooks/lib/eslint_flat_config.py",
    "lib/review/scripts/codex_pricing.py",
    "lib/review/scripts/codex_subagents.py",
    "lib/review/scripts/learning_store.py",
)


@pytest.fixture(scope="module")
def linked_checkout(installations, tmp_path_factory, request):
    controlled = installations[1]
    prefix = ROOT.parents[1]
    links = [(str((ROOT / name).relative_to(prefix)), str((ROOT / name).readlink())) for name in LINK_PATHS]
    files = {str(path.relative_to(controlled)): path.read_text()
             for path in (controlled / ROOT.relative_to(prefix)).rglob("*.py")}
    files.update({str(path.relative_to(prefix)): path.read_text()
                  for path in (ROOT / "lib/review").rglob("*.py") if not path.is_symlink()})
    for name, _ in links:
        files.pop(name, None)
        target = (prefix / name).resolve().relative_to(prefix)
        files[str(target)] = (prefix / target).read_text()
    if request.param in ("outside", "untracked"):
        name, _ = links[-1]
        target = (prefix / name).resolve().relative_to(prefix)
        del files[str(target)]
    tree, _ = make_changed_repo(tmp_path_factory.mktemp("linked-install"), files, {},
                                "Install reviewed Python links", links=links)
    return tree, request.param


def change_installation(run, change):
    root = run.installed / ROOT.relative_to(ROOT.parents[1])
    link = root / LINK_PATHS[-1]
    target = link.resolve()
    if change == "untracked":
        target.write_bytes((ROOT / LINK_PATHS[-1]).read_bytes())
    elif change == "outside":
        external = run.home / "external.py"
        external.write_bytes((ROOT / LINK_PATHS[-1]).read_bytes())
        target.symlink_to(external)
    elif change == "target":
        target.write_bytes(target.read_bytes() + b"\n")
    elif change == "missing target":
        target.unlink()
    elif change == "target replacement":
        copy = run.installed / "untracked.py"
        target.rename(copy)
        target.symlink_to(copy)
    else:
        old = link.readlink()
        link.unlink()
        if change == "blob":
            link.symlink_to("./" + str(old))
        elif change == "regular":
            link.write_bytes(target.read_bytes())


@pytest.mark.parametrize("linked_checkout", [
    "intact", "target", "blob", "regular", "missing link", "missing target",
    "untracked", "outside", "target replacement",
], indirect=True)
def test_activates_the_committed_supervision_symlinks_and_holds_on_drift_substitution_missing_links_or_escapes(
        run, linked_checkout):
    tree, change = linked_checkout
    run.installed.rename(run.home / "flat")
    shutil.copytree(tree, run.installed, symlinks=True)
    run.store.start(is_new_run=True)
    run.confirm(FIRST, STEP)
    script = run.installed / "configs/agents-cli/hooks" / HOOK
    revision = head_of(run.installed)
    command = [sys.executable, str(script)]
    approval = run.store.root.parent / APPROVAL
    if change in ("outside", "untracked"):
        change_installation(run, change)
    activated = run.execute([*command, "--activate", revision], {})
    if change == "intact":
        assert activated.get("active") is True
        assert run.stop().get("decision") == BLOCK
        assert run.store.read().spent_steps == {(run.owner.run, STEP)}
    else:
        if change not in ("outside", "untracked"):
            change_installation(run, change)
        before = run.store.read()
        assert run.stop() == {}
        assert run.store.read() == before
        if approval.exists():
            run.execute([*command, "--rollback", revision], {})
        assert run.execute([*command, "--activate", revision], {}).get("active") is False
        assert not approval.exists()
    assert run.execute([*command, "--rollback", revision], {}).get("active") is False
    assert not approval.exists()
    assert run.stop() == {}
