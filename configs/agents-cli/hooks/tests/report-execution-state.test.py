from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
import fcntl
import json
from pathlib import Path
import re
import runpy
import shlex
import shutil
import subprocess
import sys
from typing import TYPE_CHECKING

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/tests"))
if TYPE_CHECKING:
    from ...scripts.tests.quality_metrics_support import git, head_of, make_repo
    from ...lib.supervision.checkpoint import Checkpoint, Intent, Key, Need, Unresolved
    from ...lib.supervision.decision import Action, Client, GoalStatus, Owner
else:
    from quality_metrics_support import git, head_of, make_repo
    from supervision.checkpoint import Checkpoint, Intent, Key, Need, Unresolved
    from supervision.decision import Action, Client, GoalStatus, Owner


ROOT = Path(__file__).resolve().parents[2]
HOOK = "report-execution-state.py"
START = "SessionStart"
OPEN = "startup"
RESUME = "resume"
VISIBLE = "systemMessage"
SESSION = "019b5b98-72b4-7a42-8bb0-86158b4e4d17"
OTHER_SESSION = "019b5b99-0a0c-78ac-bc5c-64173db69ded"
STEP = "verified-orders"
SECRET = "private-warehouse-credential"
RECOVERED = Intent("publish-inventory", "shop/warehouse", "update-pr")
PENDING = Intent("send-orders", "shop/private-target", "create-pr")
CURRENT = "current.json"
CRASH = "crash.json"
DISPLAY = "display.json"
REPLY = "reply.json"
APPROVAL = "approved-revision"
VERSIONS = {Client.CLAUDE: "2.1.353", Client.CODEX: "0.180.0"}
REGISTRATIONS = {Client.CLAUDE: "settings.json", Client.CODEX: "codex/hooks.json"}
PUBLISH = runpy.run_path(str(ROOT / "skills/implement/scripts/tests/reconcile-publication.test.py"))
github_reader = PUBLISH["github_reader"]


def save(path, value):
    path.write_text(json.dumps(value))
    path.chmod(0o600)


def private_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


@pytest.fixture(scope="module")
def installation(tmp_path_factory):
    template = tmp_path_factory.mktemp("supervision")
    loop = ROOT / "skills/implement/scripts/implement-loop-state.py"
    sources = [loop, ROOT / PUBLISH["COMMAND"], ROOT / "hooks" / HOOK, ROOT / "hooks/supervise-execution.py",
               ROOT / "scripts/parse-fences.py", *(ROOT / "scripts/plan_tasks").glob("*.py"),
               ROOT / "hooks/run-session-stop-checks.py", ROOT / "hooks/check-unfinished-implement-units.py",
               *(ROOT / "hooks/lib").glob("*.py"), *(ROOT / "lib/supervision").glob("*.py"),
               *(ROOT / "lib/review").glob("*.py"), *(ROOT / "scripts/quality_metrics").glob("*.py"),
               *loop.parent.glob("_*.py")]
    files = {str(path.relative_to(ROOT.parents[1])): path.read_text() for path in sources}
    checkout = make_repo(template, files)
    workspace = make_repo(template / "orders", {"orders.txt": "May orders"})
    return checkout, workspace


@pytest.fixture
def home(tmp_path, installation):
    directory = tmp_path.resolve()
    checkout, workspace = installation
    installed = directory / "unix-utils"
    shutil.copytree(checkout, installed)
    shutil.copytree(workspace, directory / "orders")
    tools = private_directory(directory / "clients")
    (tools / "python3").symlink_to(sys.executable)
    for client in Client:
        stub = tools / client.value
        stub.write_text('#!/bin/sh\nprintf "%s\\n" "$0" >> "$HOME/client-launches"\n')
        stub.chmod(0o700)
    claude = private_directory(directory / ".claude")
    (claude / "hooks").symlink_to(installed / "configs/agents-cli/hooks", target_is_directory=True)
    return directory


@pytest.fixture(params=list(Client))
def client(request):
    return request.param


@dataclass(frozen=True)
class Session:
    home: Path
    store: Checkpoint
    folder: Path
    evidence: Path | None

    def record(self, **fields):
        return {"owner": asdict(self.store.owner), "version": self.store.read().version, **fields}

    def publish(self, **changes):
        details = self.record(goal=GoalStatus.ABSENT, unit="5")
        save(self.folder / CURRENT, details | changes)


def interrupted_run(home, owner):
    state = private_directory(home / ".local/state/agent-cli/supervision")
    sessions = private_directory(state / "sessions")
    client = private_directory(sessions / owner.client)
    folder = private_directory(client / owner.session)
    store = Checkpoint(private_directory(state / "checkpoints"), owner)
    evidence = store.root / f"{owner.run}.receipt"
    evidence.write_text(SECRET)
    evidence.chmod(0o600)
    initial = store.start(is_new_run=True)
    started = store.begin(intent=RECOVERED, expected_version=initial.version)
    key = Key(Action.RETRY, RECOVERED.operation)
    retry = store.reserve(key=key, expected_version=started.version)
    confirmed = store.confirm(intent=RECOVERED, expected_version=retry.version, step=STEP, evidence=evidence)
    pending = store.begin(intent=PENDING, expected_version=confirmed.version)
    store.hold(intent=PENDING, expected_version=pending.version, outcome=Unresolved.AMBIGUOUS, need=Need.READBACK)
    session = Session(home, store, folder, evidence)
    session.publish()
    return session


@pytest.fixture
def session(home, client):
    owner = Owner(client, str(home / "orders"), SESSION, "desktop-2", "orders-run")
    return interrupted_run(home, owner)


@pytest.fixture
def approval(session):
    path = session.store.root.parent / APPROVAL
    path.write_text(head_of(session.home / "unix-utils") + "\n")
    path.chmod(0o600)
    return path


def registered_commands(client, source):
    settings = json.loads((ROOT / REGISTRATIONS[client]).read_text())
    groups = settings["hooks"][START]
    commands = [hook["command"] for group in groups if re.fullmatch(group.get("matcher", ".*"), source)
                for hook in group["hooks"] if HOOK in hook.get("command", "")]
    return commands


def invoke(session, source=RESUME, **changes):
    owner = session.store.owner
    event = dict(hook_event_name=START, session_id=owner.session, source=source, cwd=owner.repository)
    commands = registered_commands(owner.client, source)
    fallback = f"python3 ~/unix-utils/configs/agents-cli/hooks/{HOOK} --client {owner.client} --version {VERSIONS[owner.client]}"
    command = commands[0] if commands else fallback
    argv = [item.replace("~/", f"{session.home}/") for item in shlex.split(command)]
    env = {"HOME": str(session.home), "PATH": str(session.home / "clients"), "PYTHONDONTWRITEBYTECODE": "1"}
    result = subprocess.run(argv, input=json.dumps(event | changes), env=env, cwd=owner.repository,
                            capture_output=True, text=True, timeout=5)
    assert result.returncode == 0, result.stderr
    assert "Traceback" not in result.stderr
    for private in (SECRET, PENDING.target, PENDING.original, PENDING.effect, RECOVERED.target):
        assert private not in result.stdout + result.stderr
    reply = json.loads(result.stdout)
    assert set(reply) <= {VISIBLE, "hookSpecificOutput"}
    return reply


def warning(session, source=RESUME, **changes):
    reply = invoke(session, source, **changes)
    return reply.get(VISIBLE, "")


def delivery_text(session, message):
    seeded = f"Interruption. Verified {STEP} ({session.evidence}). Recovered. Pending ambiguous write needs readback."
    return message or seeded


@pytest.fixture
def coordinator(home, client, github_reader):
    PUBLISH["route"](home, github_reader)
    workspace = home / "orders"
    git(workspace, "branch", PUBLISH["HEAD"])
    owner = Owner(client, str(workspace), PUBLISH["SESSION"], "desktop-2", "orders-run")
    root = private_directory(home / PUBLISH["PRIVATE_STATE"])
    folder = root / "sessions" / client / owner.session
    store = Checkpoint(private_directory(root / "checkpoints"), owner)
    run = PUBLISH["REPLAY"]["Run"](home, store, folder, home / f"implement_{owner.session}.json", home / "unix-utils")
    run.approve()
    return PUBLISH["Publication"](run, head_of(workspace))


def coordinator_session(pub, reply):
    record = reply["owner"]
    owner = Owner(**(record | {"client": Client(record["client"])}))
    store = Checkpoint(pub.run.store.root, owner)
    state = store.read()
    evidence = state.outcomes[-1].evidence if state.outcomes else None
    return Session(pub.home, store, pub.run.folder, evidence)


def assert_private_report(pub, session, source):
    client = session.store.owner.client
    other = Client.CODEX if client == Client.CLAUDE else Client.CLAUDE
    outsider = Owner(other, session.store.owner.repository, session.store.owner.session, "desktop-2", "other-run")
    foreign = Session(pub.home, Checkpoint(session.store.root, outsider), session.folder, session.evidence)
    for response in (invoke(foreign, source), invoke(session, source, cwd=str(pub.home)),
                     invoke(session, source, session_id=OTHER_SESSION), invoke(session, source, agent_id="helper")):
        assert session.store.owner.run not in str(response)
        assert str(session.evidence) not in str(response)
        assert "pending" not in response.get(VISIBLE, "").lower()


def publication_pair(pub, labels):
    plan = PUBLISH["plan_for"](pub) if labels else None
    if labels:
        pub.label(1, tasks=[pub.workflow["tasks"][0] | {"id": "1"}])
    pub.respond([pub.pull()])
    finished = pub.enroll()
    assert finished["action"] == PUBLISH["ADOPT"]
    if labels:
        git(pub.run.owner.repository, "branch", PUBLISH["PARENT"])
        pub.target = replace(pub.target, head=PUBLISH["PARENT"])
        pub.slot["target"] = asdict(pub.target)
        pub.workflow = PUBLISH["workflow"](pub.target.revision, publication_plan=str(plan))
        pub.label(2, tasks=[pub.workflow["tasks"][0] | {"id": "2"}])
        pub.respond([])
    else:
        pub.edit()
    pending = pub.enroll() if labels else pub.begin()
    assert pending["action"] == PUBLISH["BEGUN"]
    return pub, finished, pending


@pytest.mark.parametrize("source", [OPEN, RESUME])
@pytest.mark.parametrize("labels", [False, True], ids=["plain", "multiple-prs"])
def test_reports_pending_and_verified_coordinator_work_on_return_without_granting_recovery(
    coordinator, client, source, labels,
):
    pub, finished, pending = publication_pair(coordinator, labels)
    verified = coordinator_session(pub, finished)
    waiting = coordinator_session(pub, pending)
    before = waiting.store.read()
    assert not (waiting.folder / CURRENT).exists()
    assert len(registered_commands(client, source)) == 1
    assert_private_report(pub, verified, source)
    reply = invoke(waiting, source)
    message = reply.get(VISIBLE, "")

    assert finished["original"] in message
    assert str(verified.evidence) in message
    assert "pending write" in message.lower() and "read back" in message.lower()
    assert "crash" not in message.lower()
    assert message in reply["hookSpecificOutput"]["additionalContext"]
    assert warning(waiting, RESUME) == message
    for secret in (PUBLISH["TITLE"], PUBLISH["BODY"].strip(), PUBLISH["PREVIOUS"].strip(), PUBLISH["REPOSITORY"]):
        assert secret not in str(reply)
    assert not (waiting.folder / CURRENT).exists()
    assert waiting.store.read() == before
    assert pub.run.stop().get("decision") != PUBLISH["REPLAY"]["BLOCK"]
    PUBLISH["assert_blocked"](pub.reconcile())
    assert waiting.store.read() == before
    private_directory(waiting.folder)
    save(waiting.folder / DISPLAY, waiting.record(warning=message, visible=True))
    assert invoke(waiting, RESUME) == {}
    request = pub.pull()
    request["head"]["ref"] = pub.target.head
    pub.respond([request] if labels else request)
    assert pub.reconcile()["action"] == PUBLISH["ADOPT"]
    updated = warning(waiting, RESUME)
    assert pending["original"] in updated and "pending write" not in updated.lower()


@pytest.fixture(params=["truncated", "public"])
def damage(request):
    def damage_binding(path):
        if request.param == "truncated":
            path.write_text("{")
        else:
            path.chmod(0o644)

    return damage_binding


@pytest.fixture
def publications(coordinator):
    pub, finished, pending = publication_pair(coordinator, labels=True)
    verified = coordinator_session(pub, finished)
    waiting = coordinator_session(pub, pending)
    message = warning(waiting, OPEN)
    assert finished["original"] in message and str(verified.evidence) in message
    assert "pending write" in message.lower() and "read back" in message.lower()
    assert "PR-1" in message and "PR-2" in message
    return pub, verified, waiting, message


@pytest.fixture
def damaged_neighbor(publications, damage):
    pub, verified, waiting, message = publications
    root = waiting.store.root
    existing = set(root.glob("binding-*.record"))
    pub.run = replace(pub.run, state=pub.home / f"implement_{OTHER_SESSION}.json",
                      folder=waiting.folder.parent / OTHER_SESSION)
    pub.workflow = PUBLISH["workflow"](pub.target.revision, session_id=OTHER_SESSION)
    pub.finish_gates()
    request = pub.pull()
    request["head"]["ref"] = pub.target.head
    pub.respond([request])
    legacy = pub.read(PUBLISH["Request"].LEGACY, **pub.files)
    assert legacy["action"] == PUBLISH["ADOPT"]
    neighbor = coordinator_session(pub, legacy)
    intact = warning(neighbor, OPEN)
    assert legacy["original"] in intact and str(neighbor.evidence) in intact
    assert warning(waiting, OPEN) == message
    binding, = set(root.glob("binding-*.record")) - existing
    damage(binding)
    return pub, verified, waiting, neighbor, message


@pytest.mark.parametrize("source", [OPEN, RESUME])
def test_a_damaged_binding_leaves_matching_pending_and_verified_publication_reports_intact(damaged_neighbor, source):
    pub, verified, waiting, neighbor, message = damaged_neighbor
    assert len(registered_commands(waiting.store.owner.client, source)) == 1
    stores = [verified.store, waiting.store, neighbor.store]
    before = [store.read() for store in stores]
    calls = pub.calls()
    report = invoke(waiting, source)
    affected = invoke(neighbor, source)
    assert_private_report(pub, verified, source)
    assert "verify" in affected.get(VISIBLE, "").lower()
    for private in (str(neighbor.evidence), before[-1].step, str(verified.evidence), before[0].step):
        assert private not in json.dumps(affected)
    assert str(neighbor.evidence) not in json.dumps(report)
    assert before[-1].step not in json.dumps(report)
    PUBLISH["assert_blocked"](pub.read(PUBLISH["Request"].INSPECT))
    assert pub.calls() == calls
    assert [store.read() for store in stores] == before
    assert report.get(VISIBLE) == message
    assert message in report["hookSpecificOutput"]["additionalContext"]


@pytest.mark.parametrize("source", [OPEN, RESUME])
def test_a_damaged_pull_request_leaves_its_verified_sibling_visible_on_return(publications, damage, source):
    pub, verified, waiting, _ = publications
    binding, = (path for path in waiting.store.root.glob("binding-*.record")
                if json.loads(path.read_text())["owner"] == asdict(waiting.store.owner))
    damage(binding)
    before = verified.store.read(), waiting.store.read(), pub.calls()
    report = warning(verified, source)
    assert (verified.store.read(), waiting.store.read(), pub.calls()) == before
    assert "pending write" not in report.lower()
    assert "verify" in report.lower()
    assert before[0].step in report and str(verified.evidence) in report


def test_opening_and_resuming_a_matching_chat_warns_when_the_publication_binding_is_missing(coordinator):
    pub, finished, pending = publication_pair(coordinator, labels=False)
    waiting = coordinator_session(pub, pending)
    verified = coordinator_session(pub, finished)
    binding, = waiting.store.root.glob("binding-*.record")
    binding.unlink()
    before = waiting.store.read(), pub.calls()
    assert invoke(waiting, OPEN, session_id=OTHER_SESSION) == {}
    opened = invoke(waiting, OPEN)
    resumed = invoke(waiting, RESUME)

    assert (waiting.store.read(), pub.calls()) == before
    for reply in (opened, resumed):
        message = reply.get(VISIBLE, "")
        assert "verify" in message.lower()
        assert message in reply["hookSpecificOutput"]["additionalContext"]
        for private in (str(verified.evidence), finished["original"], pending["original"], waiting.store.owner.run):
            assert private not in str(reply)
        assert "pending write" not in str(reply).lower()


@pytest.mark.parametrize("source", [OPEN, RESUME])
def test_a_missing_publication_binding_leaves_its_verified_sibling_visible_with_a_warning(publications, source):
    pub, verified, waiting, _ = publications
    binding, = (path for path in waiting.store.root.glob("binding-*.record")
                if json.loads(path.read_text())["owner"] == asdict(waiting.store.owner))
    binding.unlink()
    before = verified.store.read(), waiting.store.read(), pub.calls()
    reply = invoke(verified, source)
    message = reply.get(VISIBLE, "")

    assert (verified.store.read(), waiting.store.read(), pub.calls()) == before
    assert before[0].step in message and str(verified.evidence) in message
    assert "pending write" not in str(reply).lower() and waiting.store.owner.run not in str(reply)
    assert "verify" in message.lower()
    assert message in reply["hookSpecificOutput"]["additionalContext"]


def test_fresh_chats_stay_silent_beside_unrelated_damaged_publication_bindings(damaged_neighbor):
    pub, verified, waiting, neighbor, _ = damaged_neighbor
    assert len(registered_commands(waiting.store.owner.client, OPEN)) == 1
    fresh_id = "019b5b9a-92bd-711b-a671-f78e7b36a19d"
    assert len({waiting.store.owner.session, neighbor.store.owner.session, fresh_id}) == 3
    fresh = waiting.folder.parent / fresh_id
    assert not fresh.exists()
    before = verified.store.read(), waiting.store.read(), neighbor.store.read(), pub.calls()
    reply = invoke(waiting, OPEN, session_id=fresh_id)
    assert not fresh.exists()
    assert (verified.store.read(), waiting.store.read(), neighbor.store.read(), pub.calls()) == before
    assert reply == {}


@pytest.mark.parametrize("source", [OPEN, RESUME])
def test_shows_linked_progress_recoveries_and_needed_input_on_open_and_resume(session, approval, source):
    commands = registered_commands(session.store.owner.client, source)
    before = session.store.read()
    reply = invoke(session, source)
    message = reply.get(VISIBLE, "")
    assert STEP in message
    assert len(commands) == 1
    assert str(session.evidence) in message
    assert "recover" in message.lower()
    assert "pending" in message.lower()
    assert "read" in message.lower()
    assert "ambiguous" in message.lower()
    context = reply["hookSpecificOutput"]
    assert context["hookEventName"] == START
    assert message in context["additionalContext"]
    assert session.store.read() == before


@pytest.mark.parametrize("identity", [{}, {"agent_id": "helper"}, {"agent_type": "reviewer"}],
                         ids=["chat", "agent-id", "agent-type"])
def test_fresh_chats_and_agents_start_silently_beside_an_interrupted_run(session, approval, identity):
    before = session.store.read()
    other = session.folder.parent / OTHER_SESSION
    reply = invoke(session, OPEN, session_id=OTHER_SESSION, **identity)
    resumed = warning(session, RESUME)
    assert (reply, STEP in resumed) == ({}, True)
    assert len(registered_commands(before.owner.client, OPEN)) == 1
    assert not other.exists()
    assert session.store.read() == before


@pytest.mark.parametrize("fault", ["missing", "unreadable"])
def test_open_requests_verification_when_an_associated_sessions_record_is_unavailable(session, approval, fault):
    fresh = invoke(session, OPEN, session_id=OTHER_SESSION)
    owner = replace(session.store.owner, session=OTHER_SESSION, instance="desktop-3", run="stock-run")
    other = interrupted_run(session.home, owner)
    record = other.folder / CURRENT
    if fault == "missing":
        record.unlink()
    else:
        record.chmod(0o000)
    associated = invoke(other, OPEN)
    resumed = warning(session, RESUME)
    assert (fresh, "verify" in associated.get(VISIBLE, "").lower(), STEP in resumed) == ({}, True, True)
    assert STEP not in json.dumps(associated)
    assert str(session.evidence) not in json.dumps(associated)
    assert str(other.evidence) not in json.dumps(associated)
    assert len(registered_commands(session.store.owner.client, OPEN)) == 1


@pytest.mark.parametrize("source", [OPEN, RESUME])
def test_only_the_unresolved_operation_is_held_while_independent_work_can_continue(session, approval, source):
    before = session.store.read()
    reply = invoke(session, source)
    context = reply.get("hookSpecificOutput", {}).get("additionalContext", "").lower()
    assert re.search(r"\bonly (?:the |this )?(?:pending |affected |unresolved )?(?:write|operation)\b", context)
    assert "keep work on hold" not in context
    assert "pending" in reply.get(VISIBLE, "").lower()
    assert PENDING in before.pending
    assert session.store.read() == before
    assert len(registered_commands(before.owner.client, source)) == 1


@pytest.mark.parametrize("change", [{}, {"version": 1}, {"instance": "laptop-1"}, {"run": "old-orders"}])
@pytest.mark.parametrize("source", [OPEN, RESUME])
def test_distinguishes_confirmed_crashes_from_unknown_interruptions_without_restarting(session, approval, change, source):
    before = session.store.read()
    unknown = warning(session, source, event="abnormal_exit", crashed=True).lower()
    crash = session.record(event="abnormal_exit")
    owner = replace(before.owner, **{key: value for key, value in change.items() if key != "version"})
    save(session.folder / CRASH, dict(crash, owner=asdict(owner), version=change.get("version", before.version)))
    report = warning(session, source).lower()
    assert not (session.home / "client-launches").exists()
    assert ("interrupt" in unknown, "crash" in unknown, "crash" in report) == (True, False, not change)
    assert "crash" in report or "interrupt" in report
    assert session.store.read() == before


def test_new_agents_sharing_the_parent_session_leave_its_undelivered_warning_private(session, approval):
    before = session.store.read()
    original = warning(session)
    receipt = session.folder / DISPLAY
    save(receipt, session.record(warning=delivery_text(session, original), visible=False))
    records = {path: path.read_bytes() for path in session.folder.iterdir()}
    identities = [{"agent_id": "helper"}, {"agent_type": "reviewer"}]
    opened = [invoke(session, OPEN, **identity) for identity in identities]
    ambiguous = [invoke(session, RESUME, **identity) for identity in identities]
    resumed = warning(session)
    after = {path: path.read_bytes() for path in session.folder.iterdir()}
    assert opened == [{}, {}]
    assert (STEP in original, resumed) == (True, original)
    for reply in ambiguous:
        assert "verify" in reply.get(VISIBLE, "").lower()
        assert STEP not in json.dumps(reply)
        assert str(session.evidence) not in json.dumps(reply)
    assert records == after
    assert session.store.read() == before
    assert len(registered_commands(before.owner.client, OPEN)) == 1


def confirm_pending_write(session):
    receipt = session.store.root / "orders-confirmed.receipt"
    receipt.write_text(SECRET)
    receipt.chmod(0o600)
    current = session.store.read()
    return session.store.confirm(intent=PENDING, expected_version=current.version, step="orders-sent", evidence=receipt)


@pytest.mark.parametrize("unit", [None, "5"], ids=["goal-only", "goal-with-unit"])
def test_active_goals_show_the_verified_cause_even_when_no_write_is_pending(session, approval, unit):
    before = confirm_pending_write(session)
    session.publish(goal=GoalStatus.ACTIVE, unit=unit)
    missing = warning(session, OPEN, event="abnormal_exit", crashed=True)
    crash = session.record(event="abnormal_exit")
    save(session.folder / CRASH, crash | {"version": before.version - 1})
    stale = warning(session)
    foreign = replace(before.owner, instance="laptop-1")
    save(session.folder / CRASH, crash | {"owner": asdict(foreign)})
    mismatched = warning(session)
    save(session.folder / CRASH, crash)
    confirmed = warning(session)
    for report in (missing, stale, mismatched, confirmed):
        text = report.lower()
        assert "goal" in text and "active" in text
        assert "failure" in text and ("unsupported" in text or "unavailable" in text)
        assert before.step in report
    for report in (missing, stale, mismatched):
        assert "interrupt" in report.lower() and "unknown" in report.lower()
        assert "crash" not in report.lower()
    assert "crash" in confirmed.lower()
    assert session.store.read() == before


def acknowledge_warning(session, receipt, message):
    confirmation = session.record(warning=message, visible=True)
    if receipt == REPLY:
        confirmation = session.record(role="assistant", text=f"Update\n{message}", visible=True, committed=True)
    save(session.folder / receipt, confirmation)


@pytest.mark.parametrize("receipt", [DISPLAY, REPLY])
def test_a_visible_interruption_notice_cannot_acknowledge_a_new_crash_at_the_same_version(session, approval, receipt):
    before = session.store.read()
    session.publish(goal=GoalStatus.ACTIVE, unit=None)
    original = warning(session, OPEN)
    acknowledge_warning(session, receipt, delivery_text(session, original))
    acknowledged = invoke(session)
    save(session.folder / CRASH, session.record(event="abnormal_exit"))
    updated = warning(session)
    repeated = warning(session, last_assistant_message=updated, visible=True, committed=True)
    acknowledge_warning(session, receipt, delivery_text(session, updated))
    cleared = invoke(session)
    assert ("interrupt" in original.lower(), acknowledged, "crash" in updated.lower(), cleared) == (True, {}, True, {})
    assert "active" in updated.lower()
    assert "pending" in updated.lower()
    assert updated == repeated
    assert session.store.read() == before


@pytest.mark.parametrize("facts", [
    {}, {"is_cancelled": False}, {"is_cancelled": None}, {"is_cancelled": 1}, {"is_cancelled": "true"},
], ids=["missing", "false", "unknown", "integer", "text"])
def test_only_an_explicit_private_cancellation_overrides_an_interruption_or_matching_exit(session, approval, facts):
    before = session.store.read()
    session.publish(**facts)
    claimed = warning(session, OPEN, is_cancelled=True, cancelled=True).lower()
    session.publish(is_cancelled=True)
    cancelled = warning(session, is_cancelled=False).lower()
    save(session.folder / CRASH, session.record(event="abnormal_exit"))
    after_exit = warning(session).lower()
    session.publish(is_cancelled=True, version=before.version - 1)
    stale = warning(session, is_cancelled=True).lower()
    session.publish(is_cancelled=True)
    (session.folder / CURRENT).chmod(0o644)
    unsafe = warning(session, is_cancelled=True).lower()
    assert ("cancel" in cancelled, "cancel" in after_exit) == (True, True)
    assert "crash" not in after_exit
    assert "interrupt" in claimed or "verify" in claimed
    for report in (claimed, stale, unsafe):
        assert "cancel" not in report
    for report in (stale, unsafe):
        assert "verify" in report
        assert STEP not in report
    assert session.store.read() == before


@pytest.mark.parametrize("confirmed", [False, True], ids=["empty", "all-writes-verified"])
def test_standalone_runs_need_unfinished_work_before_an_exit_can_confirm_a_crash(session, approval, confirmed):
    original = session.store.read()
    save(session.folder / CRASH, session.record(event="abnormal_exit"))
    interrupted = warning(session)
    if confirmed:
        settled = confirm_pending_write(session)
    else:
        owner = replace(original.owner, run="new-orders")
        store = Checkpoint(session.store.root, owner)
        settled = store.start(is_new_run=True)
        session = replace(session, store=store)
    session.publish(goal=GoalStatus.ABSENT, unit="5")
    save(session.folder / CRASH, session.record(event="abnormal_exit"))
    report = warning(session)
    session.publish(goal=GoalStatus.PAUSED, unit=None)
    paused = warning(session).lower()
    session.publish(goal=GoalStatus.COMPLETED, unit=None)
    completed = warning(session).lower()
    assert ("crash" in interrupted.lower(), "crash" in report.lower()) == (True, False)
    assert "pending" in interrupted.lower()
    assert not settled.pending
    assert "complete" not in report.lower()
    assert "paused" in paused and "crash" not in paused
    assert "completed" in completed and "crash" not in completed
    if confirmed:
        assert settled.step in report
        assert str(settled.outcomes[-1].evidence) in report
    else:
        assert "no verified step" in report.lower()
    assert session.store.read() == settled


@pytest.mark.parametrize("field", ["session", "run", "instance", "repository", "client", "version"])
def test_withholds_stale_and_foreign_records_despite_the_event_claiming_ownership(session, approval, field):
    owner = session.store.owner
    original = warning(session)
    other = Client.CODEX if owner.client is Client.CLAUDE else Client.CLAUDE
    version = session.store.read().version
    fields = asdict(owner)
    if field == "version":
        version -= 1
    else:
        fields[field] = other if field == "client" else "foreign"
    session.publish(owner=fields, version=version)
    result = invoke(session, **session.record(), authorized=True, current=True)
    assert (STEP in original, "verify" in result.get(VISIBLE, "").lower()) == (True, True)
    assert STEP not in json.dumps(result)
    assert original not in json.dumps(result)


@pytest.mark.parametrize("fault", ["damaged", "missing", "public", "redirected"])
def test_withholds_damaged_missing_or_unsafe_checkpoints_and_requests_verification(session, approval, fault):
    original = warning(session)
    record = session.store.root / f"{session.store.owner.run}.json"
    if fault == "damaged":
        record.write_text("{")
    elif fault == "missing":
        record.unlink()
    elif fault == "public":
        record.chmod(0o644)
    else:
        moved = record.rename(session.home / "foreign.json")
        record.symlink_to(moved)
    report = warning(session)
    assert (STEP in original, "verify" in report.lower()) == (True, True)
    assert STEP not in report
    assert str(session.evidence) not in report


@pytest.mark.parametrize("changes", [
    {"session_id": OTHER_SESSION}, {"session_id": "../" + SESSION}, {"cwd": "/work/elsewhere"},
    {"agent_id": "helper"}, {"session_id": None}, {"cwd": None},
])
def test_unknown_session_identity_holds_without_disclosing_progress(session, approval, changes):
    original = warning(session)
    reply = invoke(session, owner=asdict(session.store.owner), **changes)
    assert (STEP in original, "verify" in reply.get(VISIBLE, "").lower()) == (True, True)
    assert STEP not in json.dumps(reply)
    assert str(session.evidence) not in json.dumps(reply)


def test_interleaved_sessions_only_receive_their_own_linked_evidence(session, approval):
    other = replace(session.store.owner, session=OTHER_SESSION, instance="desktop-3", run="stock-run")
    inventory = interrupted_run(session.home, other)
    reports = [(session, inventory, warning(session)), (inventory, session, warning(inventory))]
    for current, foreign, report in reports:
        assert str(current.evidence) in report
        assert str(foreign.evidence) not in report


def test_withholds_the_other_clients_checkpoint_even_when_session_and_repository_match(session, approval):
    owner = session.store.owner
    client = Client.CODEX if owner.client is Client.CLAUDE else Client.CLAUDE
    foreign = replace(owner, client=client, run="stock-run")
    other = interrupted_run(session.home, foreign)
    initial = warning(session)
    other.publish(**session.record())
    result = invoke(other)
    assert (str(session.evidence) in initial, STEP in json.dumps(result)) == (True, False)
    assert str(session.evidence) not in json.dumps(result)


@pytest.mark.parametrize("fault", ["deleted", "symlink", "public"])
def test_keeps_secrets_out_of_summaries_and_reports_missing_evidence(session, approval, fault):
    original = warning(session)
    if fault == "deleted":
        session.evidence.unlink()
    elif fault == "symlink":
        elsewhere = session.evidence.rename(session.home / "foreign.receipt")
        session.evidence.symlink_to(elsewhere)
    else:
        session.evidence.chmod(0o644)
    report = warning(session)
    assert (str(session.evidence) in original, "evidence" in report.lower()) == (True, True)
    assert str(session.evidence) not in report
    assert STEP not in report


def test_reports_unsupported_events_for_goals_without_tasks(session, approval):
    session.publish(goal=GoalStatus.ACTIVE, unit=None)
    report = warning(session).lower()
    assert "goal" in report
    assert "task" not in report
    assert "failure" in report
    assert "unavailable" in report or "unsupported" in report


def test_repeats_a_pending_warning_on_resume_after_exit_before_the_first_reply(session, approval):
    original = warning(session, OPEN)
    expected = delivery_text(session, original)
    unverified = warning(session, last_assistant_message=expected, visible=True, committed=True)
    resumed = warning(session)
    assert [original, unverified, resumed] == [expected] * 3
    assert STEP in original


def test_concurrent_resumes_keep_the_same_warning_until_delivery(session, approval):
    original = warning(session)
    expected = delivery_text(session, original)
    with ThreadPoolExecutor(max_workers=2) as workers:
        replies = list(workers.map(warning, [session, session]))
    resumed = warning(session)
    assert [original, *replies, resumed] == [expected] * 4
    assert STEP in original


def test_resume_retains_pending_progress_beside_a_reader_and_hides_it_until_a_writer_releases(session, approval):
    before = session.store.read()
    state = session.store.root.parent
    records = {path: path.read_bytes() for path in state.rglob("*") if path.is_file()}
    original = warning(session)
    lock = session.store.root / f"{before.owner.run}.lock"
    with lock.open("rb") as held:
        fcntl.flock(held, fcntl.LOCK_SH | fcntl.LOCK_NB)
        shared = warning(session)
    after_reader = warning(session)
    with lock.open("rb") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        exclusive = invoke(session)
    after_writer = warning(session)
    final = {path: path.read_bytes() for path in state.rglob("*") if path.is_file()}
    assert [shared, after_reader, after_writer] == [original] * 3
    assert STEP in original and "pending" in original.lower()
    assert "verify" in exclusive.get(VISIBLE, "").lower()
    assert STEP not in json.dumps(exclusive)
    assert str(session.evidence) not in json.dumps(exclusive)
    assert len(registered_commands(before.owner.client, RESUME)) == 1
    assert session.store.read() == before
    assert final == records


@pytest.mark.parametrize("receipt", [DISPLAY, REPLY])
def test_clears_only_the_warning_confirmed_visible_in_the_matching_session(session, approval, receipt):
    original = warning(session, OPEN)
    expected = delivery_text(session, original)
    confirmation = session.record(warning=expected, visible=True)
    if receipt == REPLY:
        confirmation = session.record(role="assistant", text=f"Update\n{expected}", visible=True, committed=True)
    save(session.folder / receipt, confirmation)
    acknowledged = invoke(session)
    resumed = invoke(session)
    prior = session.store.read()
    session.store.hold(intent=PENDING, expected_version=prior.version,
                       need=Need.USER_INPUT, outcome=Unresolved.EXHAUSTED)
    session.publish()
    updated = warning(session)
    assert (STEP in original, acknowledged, resumed, STEP in updated) == (True, {}, {}, True)
    assert updated != original
    assert "input" in updated.lower()
    assert "exhausted" in updated.lower()


@pytest.mark.parametrize("changes", [
    {"committed": False}, {"committed": 1}, {"visible": False}, {"role": "user"},
    {"text": STEP}, {"text": ""}, {"version": 1},
])
def test_uncommitted_hidden_partial_or_stale_replies_leave_the_warning_pending(session, approval, changes):
    original = warning(session)
    expected = delivery_text(session, original)
    receipt = session.record(role="assistant", text=expected, visible=True, committed=True)
    save(session.folder / REPLY, receipt | changes)
    resumed = warning(session)
    assert [original, resumed] == [expected, expected]
    assert STEP in resumed


@pytest.mark.parametrize("field", ["session", "run", "instance", "client", "repository"])
@pytest.mark.parametrize("receipt", [DISPLAY, REPLY])
def test_another_owners_receipt_cannot_clear_the_pending_warning(session, approval, field, receipt):
    original = warning(session)
    expected = delivery_text(session, original)
    result = session.record(visible=True, warning=expected)
    if receipt == REPLY:
        result = session.record(role="assistant", text=expected, visible=True, committed=True)
    result["owner"][field] = "foreign"
    save(session.folder / receipt, result)
    resumed = warning(session)
    assert [original, resumed] == [expected, expected]
    assert STEP in resumed


@pytest.mark.parametrize("fault", ["hidden", "partial", "interrupted", "public", "symlink", "stale"])
def test_unverified_display_receipts_leave_the_warning_pending(session, approval, fault):
    original = warning(session)
    expected = delivery_text(session, original)
    path = session.folder / DISPLAY
    confirmation = session.record(visible=True, warning=expected)
    save(path, confirmation)
    if fault == "interrupted":
        path.write_text("{")
    elif fault == "symlink":
        path.symlink_to(path.rename(session.home / DISPLAY))
    elif fault == "public":
        path.chmod(0o644)
    else:
        changes = {"hidden": {"visible": False}, "partial": {"warning": STEP}, "stale": {"version": 1}}
        save(path, confirmation | changes[fault])
    resumed = warning(session)
    assert [original, resumed] == [expected, expected]
    assert STEP in resumed


@pytest.mark.parametrize("fault", ["missing", "workspace", "public", "redirected", "malformed"])
def test_only_private_approval_of_the_installed_revision_enables_the_report(session, approval, fault):
    current = approval.read_text()
    workspace = head_of(Path(session.store.owner.repository))
    initial = warning(session)
    if fault == "workspace":
        approval.write_text(workspace + "\n")
    elif fault == "missing":
        approval.unlink()
    elif fault == "public":
        approval.chmod(0o644)
    elif fault == "redirected":
        approval.symlink_to(approval.rename(session.home / APPROVAL))
    else:
        approval.write_text(current + workspace)
    before = session.store.read()
    disabled = invoke(session, active=True, approved_revision=current.strip(), **session.record())
    assert (STEP in initial, disabled) == (True, {})
    assert current.strip() != workspace
    assert session.store.read() == before


@pytest.mark.parametrize("source", ["fork", "compact", "clear", "unexpected"])
def test_unrelated_session_events_cannot_clear_the_outstanding_warning(session, approval, source):
    original = warning(session)
    expected = delivery_text(session, original)
    unrelated = invoke(session, source, last_assistant_message=expected)
    resumed = warning(session)
    assert (original, unrelated, resumed) == (expected, {}, expected)
    assert STEP in resumed


@pytest.mark.parametrize("goal", [GoalStatus.UNKNOWN, GoalStatus.STATUS_UNKNOWN])
@pytest.mark.parametrize("receipt", [DISPLAY, REPLY])
def test_unknown_goal_states_keep_their_status_and_require_a_new_receipt_for_a_confirmed_crash(
    session, approval, goal, receipt,
):
    before = session.store.read()
    session.publish(goal=goal)
    original = warning(session, OPEN, event="abnormal_exit")
    acknowledge_warning(session, receipt, delivery_text(session, original))
    acknowledged = invoke(session)
    crash = session.record(event="abnormal_exit")
    save(session.folder / CRASH, crash | {"version": before.version - 1})
    stale = invoke(session)
    save(session.folder / CRASH, crash)
    updated = warning(session)
    repeated = warning(session)
    acknowledge_warning(session, receipt, delivery_text(session, updated))
    cleared = invoke(session)
    session.publish(goal=GoalStatus.PAUSED)
    paused = warning(session).lower()
    session.publish(goal=GoalStatus.COMPLETED)
    completed = warning(session).lower()
    session.publish(goal=goal, is_cancelled=True)
    cancelled = warning(session).lower()
    assert ("interrupt" in original.lower(), acknowledged, stale, "crash" in updated.lower(), cleared) == (
        True, {}, {}, True, {},
    )
    assert updated == repeated
    assert "crash" not in original.lower()
    for report in (original, updated):
        status = report.lower().replace("_", " ")
        assert f"goal {goal.value.replace('_', ' ')}" in status
        assert "pending" in status and "read" in status
    assert "paused" in paused and "completed" in completed and "cancel" in cancelled
    assert all("crash" not in control for control in (paused, completed, cancelled))
    assert session.store.read() == before


def add_invoice_writes(store, *, invoices, resolution=None):
    current = store.read()
    for invoice in invoices:
        intent = replace(PENDING, target=f"shop/unpublished-invoice-{invoice}")
        current = store.begin(intent=intent, expected_version=current.version)
        if resolution is not None:
            outcome, need = resolution
            current = store.hold(intent=intent, expected_version=current.version, outcome=outcome, need=need)
    return current


def test_pending_counts_distinguish_repeated_reports_from_distinct_writes_and_unclassified_work(session, approval):
    first = warning(session, OPEN)
    readback = (Unresolved.AMBIGUOUS, Need.READBACK)
    pair = add_invoice_writes(session.store, invoices=[12], resolution=readback)
    session.publish()
    second = warning(session)
    session.store.hold(intent=PENDING, expected_version=pair.version, outcome=Unresolved.AMBIGUOUS, need=Need.READBACK)
    session.publish()
    repeated = warning(session)
    user_input = (Unresolved.EXHAUSTED, Need.USER_INPUT)
    add_invoice_writes(session.store, invoices=range(13, 16), resolution=user_input)
    add_invoice_writes(session.store, invoices=range(16, 20))
    session.publish()
    mixed = invoke(session)
    current = add_invoice_writes(session.store, invoices=range(20, 44), resolution=readback)
    session.publish()
    many = invoke(session)
    assert (Unresolved.AMBIGUOUS.value in first.lower(), first != second, second == repeated) == (True, True, True)
    for reply, ambiguous in [(mixed, 2), (many, 26)]:
        text = reply.get(VISIBLE, "").lower()
        assert re.search(rf"\b{ambiguous} {Unresolved.AMBIGUOUS.value}\b", text)
        assert re.search(rf"\b3 {Unresolved.EXHAUSTED.value}\b", text)
        assert re.search(r"\b4 (?:other |remaining |unclassified )?pending\b", text)
        assert "input" in text and "read" in text
        assert "unpublished-invoice" not in json.dumps(reply)
    assert len(many[VISIBLE]) <= len(mixed[VISIBLE]) + 16
    assert session.store.read() == current


def recover_transfer(store, sequence):
    intent = replace(RECOVERED, target=f"shop/private-transfer-{sequence}")
    step = f"transfer-verified-{sequence}"
    receipt = store.root / f"{step}.receipt"
    receipt.write_text(SECRET)
    receipt.chmod(0o600)
    pending = store.begin(intent=intent, expected_version=store.read().version)
    key = Key(Action.RETRY, intent.operation)
    retry = store.reserve(key=key, expected_version=pending.version)
    store.confirm(intent=intent, expected_version=retry.version, step=step, evidence=receipt)


@pytest.mark.parametrize("earlier", [0, 12], ids=["one-recovery", "long-history"])
def test_the_latest_recovery_and_last_verified_step_each_link_their_own_private_evidence(session, approval, earlier):
    for sequence in range(earlier):
        recover_transfer(session.store, sequence)
    confirmed = confirm_pending_write(session)
    recovered, latest = confirmed.outcomes[-2:]
    session.publish()
    reply = invoke(session)
    report = reply.get(VISIBLE, "")
    recovered.evidence.chmod(0o644)
    unsafe = invoke(session)
    assert (recovered.step in report, str(recovered.evidence) in report) == (True, True)
    assert latest.step in report and str(latest.evidence) in report
    assert "recover" in report.lower()
    if earlier:
        assert re.search(rf"\b{earlier} (earlier|other|more|omitted)\b", report.lower())
        assert str(session.evidence) not in report
    assert "private-transfer" not in json.dumps(reply)
    assert "verify" in unsafe.get(VISIBLE, "").lower()
    assert str(recovered.evidence) not in json.dumps(unsafe)
    assert recovered.step not in json.dumps(unsafe)


def test_readback_after_a_retry_reservation_reports_the_latest_recovery_without_claiming_a_retry_ran(session, approval):
    owner = replace(session.store.owner, run="inventory-reconciliation")
    store = Checkpoint(session.store.root, owner)
    initial = store.start(is_new_run=True)
    pending = store.begin(intent=RECOVERED, expected_version=initial.version)
    receipt = store.root / "inventory-published.receipt"
    save(receipt, {"operation": RECOVERED.operation, "step": STEP, "credential": SECRET})
    key = Key(Action.RETRY, RECOVERED.operation)
    reserved = store.reserve(key=key, expected_version=pending.version)
    restarted = Checkpoint(store.root, owner)
    resumed = restarted.start(is_new_run=False)
    readback = json.loads(receipt.read_text())
    verified = restarted.confirm(intent=RECOVERED, expected_version=resumed.version,
                                 step=readback["step"], evidence=receipt)
    session = replace(session, store=restarted, evidence=receipt)
    session.publish()
    reply = invoke(session, RESUME)
    report = reply.get(VISIBLE, "")
    assert re.search(r"\b(?:retry|retried|retries)\b", json.dumps(reply).lower()) is None
    assert re.search(r"\b(?:last|latest) recovery\b", report.lower())
    assert "recovered operations: 1" in report.lower()
    assert STEP in report and report.count(str(receipt)) == 1
    assert resumed == reserved
    assert readback["operation"] == RECOVERED.operation
    assert restarted.read() == verified
