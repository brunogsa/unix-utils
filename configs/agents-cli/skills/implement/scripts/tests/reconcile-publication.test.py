import compileall
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import asdict, replace
from email.utils import formatdate
from enum import Enum
import json
from pathlib import Path
from py_compile import PycInvalidationMode
import runpy
import shutil
import socket
import subprocess
import sys
import time
from urllib.parse import parse_qs, urlsplit


import pytest


sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts/tests"))
from quality_metrics_support import commit_all, git, head_of, make_repo
from shell_stub import cached_executable
from supervision.activation import APPROVAL, STATE_ROOT
from supervision.checkpoint import Checkpoint, Intent, Need, PendingNeed, Unresolved
from supervision.decision import Action, Cause, Client, GoalStatus, Owner
from supervision.effects import Target


ROOT = Path(__file__).resolve().parents[4]
REPLAY = runpy.run_path(str(ROOT / "hooks/tests/supervise-execution.test.py"))
SESSION = REPLAY["SESSION"]
UNIT = REPLAY["TASK"]
STEP = REPLAY["STEP"]
private = REPLAY["private"]
save = REPLAY["save"]
PREFIX = ROOT.relative_to(ROOT.parents[1])
COMMAND = "skills/implement/scripts/reconcile-publication.py"
REPOSITORY = "shop/orders"
HEAD = "feature/orders"
BASE = "main"
PARENT = "feature/taxes"
SIBLING = "feature/discounts"
PARENTS = "PR-2, PR-1"
NUMBER = 41
TITLE = "Check the order total"
BODY = "Résumé of private order evidence\n\nValidated the revised amount.\n"
PREVIOUS = "Original private delivery report\n"
FOREIGN = Intent("publication-other", REPOSITORY, "create")
INITIALIZED = "initialized"
FRESH = "fresh"
BEGUN = "begun"
PREPARED = "prepared"
PENDING = "pending"
ADOPT = "adopt"
HELD = {Action.HOLD, Action.DEFER}
READ_LIMIT = 100
OLD_RESPONSE_SECONDS = 86400
PRIVATE_STATE = STATE_ROOT.relative_to(Path.home())


class Change(str, Enum):
    CREATE = "create"
    EDIT = "edit"


class Request(str, Enum):
    INITIALIZE = "initialize"
    INSPECT = "inspect"
    LEGACY = "legacy"
    BEGIN = "begin"
    RECONCILE = "reconcile"


FAKE_READER = """
import json
import os
from pathlib import Path
import socket
import sys

home = Path.home()
args = sys.argv[1:]
with (home / "calls").open("a") as out:
    print(json.dumps(args), file=out)
if args[0] != "api" or "--include" not in args or "--method" not in args or args[args.index("--method")+1] != "GET":
    sys.exit(3)
answers = sorted(home.glob("reply-*"))
response = answers[0]
if len(answers) > 1:
    content = response.read_text()
    response.unlink()
else:
    content = response.read_text()
if (home / "pause-read").exists():
    os.chdir(home)
    with socket.socket(socket.AF_UNIX) as barrier:
        barrier.settimeout(2)
        barrier.connect("pause-read")
        barrier.recv(1)
print(content, end="")
"""


def pending_task(unit):
    return dict(id=unit, status="pending", depends_on=[], branch="", worktree_path="")


def workflow(revision, **changes):
    return dict(
        version=4, session_id=SESSION, slug="verify-orders", pr_label="", phase="tasks",
        start_sha=revision, batch_base_sha="", base=dict(ref=BASE, branch_override=None),
        tasks=[pending_task(UNIT)], attempts=[], gate_dispatches=0, review_gate_dispatches=0,
        baseline=dict(log_path="", failures=[], inventory=[]),
        repo_green_gate=dict(wanted=True), quality_gate=dict(wanted=True, auto_fix=True, reports=[]),
        worktree=dict(created=False, path="", branch=""), pr=dict(wanted=True, ticket=""),
        watch=dict(wanted=True, auto_solve=True), stack=dict(wanted=False, order=[], refused=""),
    ) | changes


@pytest.fixture(scope="module")
def checkout(tmp_path_factory, request):
    mode = getattr(request, "param", "production")
    scripts = (ROOT / COMMAND).parent
    sources = [ROOT / REPLAY["LOOP"], ROOT / COMMAND, ROOT / "hooks" / REPLAY["HOOK"],
               ROOT / "hooks" / REPLAY["CLAUDE_STOP"], ROOT / "hooks/report-execution-state.py",
               ROOT / "hooks/check-unfinished-implement-units.py", *scripts.glob("_*.py"),
               *(ROOT / "hooks/lib").glob("*.py"), *(ROOT / "lib/supervision").glob("*.py"),
               *(ROOT / "lib/review").glob("*.py"), *(ROOT / "scripts/quality_metrics").glob("*.py"),
               ROOT / "scripts/parse-fences.py", *(ROOT / "scripts/plan_tasks").glob("*.py")]
    files = {str(source.relative_to(ROOT.parents[1])): source.read_text() for source in sources}
    if mode == "controlled":
        adapter = ROOT / "hooks/tests/supervision_replay.py"
        files[str(PREFIX / "lib/supervision/live.py")] = adapter.read_text()
    tree = make_repo(tmp_path_factory.mktemp("publication"), files)
    compiled = compileall.compile_dir(
        tree / PREFIX / "lib/supervision", quiet=1, invalidation_mode=PycInvalidationMode.CHECKED_HASH,
    )
    assert compiled
    return tree, mode


@pytest.fixture(scope="module")
def orders_repo(tmp_path_factory):
    repo = make_repo(tmp_path_factory.mktemp("orders"), {"orders.py": "total = 13\n"})
    git(repo, "branch", HEAD)
    return repo


@pytest.fixture(scope="module")
def github_reader(tmp_path_factory):
    gh = cached_executable(f"#!{sys.executable}\n" + FAKE_READER)
    gh.chmod(0o500)
    home = tmp_path_factory.mktemp("reader")
    preflight = subprocess.run([gh, "--version"], env={"HOME": str(home)}, timeout=10)
    assert preflight.returncode == 3
    return gh


def route(home, github_reader):
    tools = private(home / "bin")
    (tools / "gh").symlink_to(github_reader)
    (tools / "python3").symlink_to(sys.executable)
    (tools / "git").symlink_to("/usr/bin/git")


class Publication:
    def __init__(self, replay, revision):
        self.run = replay
        self.home = replay.home
        self.script = replay.installed / PREFIX / COMMAND
        self.target = Target(REPOSITORY, HEAD, revision, BASE)
        self.slot = dict(client=replay.owner.client, kind=Change.CREATE, target=asdict(self.target))
        self.title = self.home / "title"
        self.body = self.home / "body"
        self.previous = self.home / "previous"
        for path, value in ((self.title, TITLE), (self.body, BODY), (self.previous, PREVIOUS)):
            path.write_text(value)
            path.chmod(0o600)
        self.files = dict(title_file=str(self.title), body_file=str(self.body))
        self.workflow = workflow(revision)
        self.write()
        self.respond([])

    def write(self, **changes):
        self.workflow.update(changes)
        save(self.run.state, self.workflow)

    def label(self, index, **changes):
        name = f"implement_{SESSION}_pr{index}.json"
        self.run = replace(self.run, state=self.home / name)
        self.write(pr_label=f"PR-{index}", **changes)

    def finish_gates(self):
        self.write(phase="tails", tasks=[self.workflow["tasks"][0] | {"status": "done"}],
                   batch_base_sha=self.workflow["start_sha"])

    def read(self, action, **changes):
        request = dict(action=action, client=self.run.owner.client)
        if action != Request.INITIALIZE:
            request.update(self.slot)
        return self.execute([self.script, self.run.state], request | changes)

    def execute(self, args, request):
        env = dict(HOME=str(self.home), PATH=str(self.home / "bin"), PYTHONDONTWRITEBYTECODE="1",
                   GH_CONFIG_DIR=str(self.home / ".config/gh"), LANG="C.UTF-8")
        result = subprocess.run([sys.executable, *map(str, args)], cwd=self.run.owner.repository,
                                env=env, input=json.dumps(request), text=True, capture_output=True, timeout=10)
        assert result.returncode == 0, result.stderr
        for secret in (BODY.strip(), PREVIOUS.strip(), TITLE):
            assert secret not in result.stdout + result.stderr + repr(result.args) + self.run.state.read_text()
        return json.loads(result.stdout or "{}")

    def respond(self, *replies, headers="", status=200, dated=True):
        for previous in self.home.glob("reply-*"):
            previous.unlink()
        for index, data in enumerate(replies):
            date = f"Date: {formatdate(usegmt=True)}\r\n" if dated else ""
            payload = data if isinstance(data, str) else json.dumps(data)
            (self.home / f"reply-{index}").write_text(
                f"HTTP/2.0 {status} Response\r\n{date}{headers}\r\n{payload}")

    def pull(self, **changes):
        repo = {"full_name": REPOSITORY}
        return dict(number=NUMBER, draft=True, state="open", title=TITLE, body=BODY,
                    head=dict(ref=HEAD, sha=self.target.revision, repo=repo),
                    base=dict(ref=BASE, repo=repo)) | changes

    def calls(self):
        log = self.home / "calls"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def begin(self):
        fresh = self.read(Request.INSPECT)
        self.fresh = fresh
        self.begin_request = cursor(fresh) | self.files
        self.begun = self.read(Request.BEGIN, **self.begin_request)
        self.bound = cursor(self.begun)
        return self.begun

    def enroll(self):
        self.initial = self.read(Request.INITIALIZE)
        self.finish_gates()
        return self.begin()

    def reconcile(self, **changes):
        return self.read(Request.RECONCILE, **(self.bound | changes))

    def observe_failure(self, **changes):
        snapshot = self.run.store.read()
        intent = next((entry for entry in snapshot.pending if entry.original == self.bound["original"]), FOREIGN)
        self.run.failure(**({"operation": intent.operation} | changes))
        return intent

    def edit(self):
        self.slot = dict(client=self.run.owner.client, kind=Change.EDIT, target=asdict(self.target), number=NUMBER)
        self.files = dict(previous_body_file=str(self.previous), body_file=str(self.body))
        self.respond(self.pull(body=PREVIOUS))


def cursor(reply):
    return dict(owner=reply.get("owner"), original=reply.get("original"), expected_version=reply.get("version"))


@pytest.fixture
def publication(tmp_path, checkout, orders_repo, github_reader, request):
    tree, mode = checkout
    home = tmp_path.resolve()
    route(home, github_reader)
    installed = home / "unix-utils"
    shutil.copytree(tree, installed)
    workspace = shutil.copytree(orders_repo, home / "repo")
    client = getattr(request, "param", Client.CODEX)
    owner = Owner(client, str(workspace), SESSION, "desktop-1", "orders-run")
    root = private(home / PRIVATE_STATE)
    sessions = private(root / "sessions")
    folder = private(private(sessions / client) / SESSION)
    store = Checkpoint(private(root / "checkpoints"), owner)
    state = home / f"implement_{SESSION}.json"
    run = REPLAY["Run"](home, store, folder, state, installed)
    run.approve()
    if mode == "controlled":
        save(home / "identity", asdict(owner))
        run.observe()
        store.start(is_new_run=True)
        run.confirm(REPLAY["FIRST"], STEP)
    return Publication(run, head_of(workspace))


def assert_private_copy(reply, key, expected, home):
    frozen = Path(reply.get(key, ""))
    assert frozen.resolve().is_relative_to(home / PRIVATE_STATE)
    assert not frozen.is_symlink()
    assert frozen.stat().st_mode & 0o777 == 0o600
    assert frozen.read_text() == expected


def assert_blocked(reply):
    assert reply.get("action") in HELD
    assert reply.get("reason")
    assert not {"title_file", "body_file"}.intersection(reply)


def assert_reads_only(pub, *, edit=False):
    calls = pub.calls()
    assert calls
    for args in calls:
        assert args[0] == "api" and "--include" in args
        assert args[args.index("--method") + 1] == "GET"
        assert all(value not in repr(args) for value in (TITLE, BODY.strip(), PREVIOUS.strip()))
        url = urlsplit(next(arg for arg in args if arg.lstrip("/").startswith("repos/")))
        path = f"repos/{REPOSITORY}/pulls"
        assert url.path.lstrip("/") == (f"{path}/{NUMBER}" if edit else path)
        if not edit:
            query = parse_qs(url.query)
            assert query == {"state": ["all"], "head": [f"{REPOSITORY.split('/')[0]}:{HEAD}"],
                             "per_page": [str(READ_LIMIT)]}


@pytest.mark.parametrize("change", list(Change))
def test_rejects_a_missing_publication_branch_even_when_head_has_the_requested_revision(publication, change):
    pub = publication
    if change == Change.EDIT:
        pub.edit()
    git(pub.run.owner.repository, "branch", "-m", HEAD, "feature/other")
    pub.read(Request.INITIALIZE)
    pub.finish_gates()
    refused = pub.begin()

    assert_blocked(refused)
    assert pub.calls() == []
    git(pub.run.owner.repository, "branch", HEAD)
    assert pub.begin()["action"] == BEGUN


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
@pytest.mark.parametrize("change", list(Change))
def test_withholds_a_retry_after_the_reserved_branch_disappears(publication, change):
    pub = publication
    if change == Change.EDIT:
        pub.edit()
    pub.enroll()
    intent = pub.observe_failure()
    git(pub.run.owner.repository, "branch", "-m", HEAD, "feature/other")
    refused = pub.reconcile()

    assert_blocked(refused)
    assert pub.run.store.read().pending == {intent}
    assert not pub.run.store.read().spent_operations


def plan_for(pub, parents=PARENTS, *, tasks=UNIT):
    plan = pub.home / "plan_verify-orders.md"
    plan.write_text(
        "## Task Breakdown\n\n### 1. [Done] Discounts\n### 2. [Done] Taxes\n### 5. Orders\n\n"
        "## PR Breakdown\n\n"
        "1. **[Done] PR-1** - Discounts. Tasks: 1. Depends on: none.\n"
        "2. **[Done] PR-2** - Taxes. Tasks: 2. Depends on: none.\n"
        f"3. **PR-3** - Orders. Tasks: {tasks}. Depends on: {parents}.\n"
    )
    plan.chmod(0o600)
    pub.label(3, publication_plan=str(plan))
    return plan


def record_parents(pub, plan):
    text = plan.read_text()
    for title, name in (("Discounts", SIBLING), ("Taxes", PARENT)):
        clause = f"Depends on: none. Branch: `{name}`."
        row = next(line for line in text.splitlines() if f" - {title}." in line)
        text = text.replace(row, row.replace("Depends on: none.", clause))
        git(pub.run.owner.repository, "branch", name)
        git(pub.run.owner.repository, "update-ref", f"refs/remotes/origin/{name}", "HEAD")
    plan.write_text(text)


def finish_layers(pub):
    first = pub.workflow["tasks"][0] | {"branch": HEAD}
    second = first | {"id": "6", "branch": "feature/invoices", "depends_on": [UNIT]}
    git(pub.run.owner.repository, "branch", second["branch"])
    pub.write(tasks=[first, second], stack=dict(wanted=True, order=[UNIT, "6"], refused=""))
    initial = pub.read(Request.INITIALIZE)
    pub.write(phase="tails", tasks=[task | {"status": "done"} for task in (first, second)],
              batch_base_sha=pub.workflow["start_sha"])
    pub.slot["layer"] = UNIT
    return initial


@pytest.mark.parametrize("parents,stack", [("PR-2", False), (PARENTS, False), (PARENTS, True)])
def test_uses_the_verified_first_parent_for_a_dependent_pr_and_its_first_stack_layer(publication, parents, stack):
    pub = publication
    plan = plan_for(pub, parents, tasks=f"{UNIT}, 6" if stack else UNIT)
    if stack:
        initial = finish_layers(pub)
    else:
        initial = pub.read(Request.INITIALIZE)
        pub.finish_gates()
    record_parents(pub, plan)
    setup = pub.read(Request.INSPECT)
    other = pub.read(Request.INSPECT, target=asdict(replace(pub.target, base=SIBLING)))
    pub.slot.update(target=asdict(replace(pub.target, base=PARENT)))
    first = pub.begin()

    assert initial["action"] == INITIALIZED
    assert first["action"] == BEGUN
    assert_blocked(setup)
    assert_blocked(other)
    assert first["target"]["base"] == PARENT
    if stack:
        pub.slot.update(layer="6", target=asdict(replace(pub.target, head="feature/invoices", base=HEAD)))
        assert pub.begin()["action"] == BEGUN


@pytest.mark.parametrize("fault", ["missing plan", "other path", "new parents", "other label",
                                  "missing branch", "no remote", "no local", "different tips", "not ancestor"])
def test_rejects_incomplete_or_changed_parent_evidence_before_binding_a_dependent_draft(publication, fault):
    pub = publication
    plan = plan_for(pub)
    initial = pub.read(Request.INITIALIZE)
    pub.finish_gates()
    record_parents(pub, plan)
    baseline = plan.read_text()
    pub.slot.update(target=asdict(replace(pub.target, base=PARENT)))
    repo = Path(pub.run.owner.repository)
    remote = f"refs/remotes/origin/{SIBLING}"
    if fault == "missing plan":
        plan.unlink()
    elif fault == "other path":
        pub.write(publication_plan=str(plan.rename(pub.home / "another.md")))
    elif fault == "new parents":
        plan.write_text(baseline.replace(PARENTS, "PR-2"))
    elif fault == "other label":
        plan.write_text(baseline.replace("PR-3", "PR-4"))
    elif fault == "missing branch":
        plan.write_text(baseline.replace(f" Branch: `{SIBLING}`.", ""))
    elif fault == "no remote":
        git(repo, "update-ref", "-d", remote)
    elif fault == "no local":
        git(repo, "update-ref", "-d", f"refs/heads/{SIBLING}")
    else:
        (repo / "later").write_text("new sibling work")
        commit_all(repo, "Advance sibling beyond the child")
        git(repo, "update-ref", remote, "HEAD")
        if fault == "not ancestor":
            git(repo, "update-ref", f"refs/heads/{SIBLING}", "HEAD")
    refused = pub.begin()

    assert initial["action"] == INITIALIZED
    assert_blocked(refused)
    assert not pub.calls()
    assert_blocked(pub.read(Request.INSPECT, target=asdict(pub.target)))


@pytest.mark.parametrize("override", [None, "release"])
def test_preserves_the_selected_root_base_while_requiring_a_verified_plan_for_a_label(publication, override):
    pub = publication
    task = pub.workflow["tasks"][0] | {"id": "1"}
    pub.label(1, base=dict(ref=BASE, branch_override=override), tasks=[task])
    missing = pub.read(Request.INITIALIZE)
    assert_blocked(missing)
    path = plan_for(pub)
    pub.label(1)
    pub.slot.update(target=asdict(replace(pub.target, base=override or BASE)))
    path.chmod(0o644)
    assert_blocked(pub.read(Request.INITIALIZE))
    path.chmod(0o600)
    assert pub.enroll()["action"] == BEGUN


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
@pytest.mark.parametrize("publication", list(Client), indirect=True)
@pytest.mark.parametrize("enrollment", [Request.INITIALIZE, Request.LEGACY])
@pytest.mark.parametrize("change", list(Change))
def test_a_linked_session_adopts_an_exact_first_read_match_once_and_keeps_the_result_readable(
    publication, enrollment, change,
):
    pub = publication
    if enrollment == Request.INITIALIZE:
        assert pub.read(Request.INITIALIZE)["action"] == INITIALIZED
    pub.finish_gates()
    if change == Change.EDIT:
        pub.edit()
    pub.respond(pub.pull() if change == Change.EDIT else [pub.pull()])
    link = pub.run.folder / "current.json"
    session = json.loads(link.read_text())
    before = pub.run.store.read()
    adopted = pub.begin() if enrollment == Request.INITIALIZE else pub.read(Request.LEGACY, **pub.files)

    assert adopted.get("action") == ADOPT, adopted
    confirmed = pub.run.store.read()
    assert adopted == dict(action=ADOPT, number=NUMBER, owner=asdict(pub.run.owner),
                           original=confirmed.step, version=confirmed.version)
    assert confirmed.outcomes[:-1] == before.outcomes
    assert confirmed.outcomes[-1].intent.original == confirmed.step
    assert not confirmed.pending
    assert confirmed.spent_operations == before.spent_operations
    assert json.loads(link.read_text()) == session | {"version": confirmed.version}
    assert pub.read(Request.INSPECT) == adopted
    assert_blocked(pub.read(Request.BEGIN, **cursor(adopted), **pub.files))
    assert_blocked(pub.read(Request.LEGACY, **pub.files))
    assert pub.read(Request.INSPECT) == adopted
    assert len(pub.calls()) == 1
    assert_reads_only(pub, edit=change == Change.EDIT)
    assert pub.run.store.read() == confirmed

    save(link, session)
    assert_blocked(pub.read(Request.INSPECT))
    assert json.loads(link.read_text()) == session
    assert pub.run.store.read() == confirmed


def prepare_batch(pub, unit, label):
    pub.workflow = workflow(pub.target.revision, slug=f"orders-{unit}")
    task = pending_task(unit)
    if label:
        plan = pub.home / f"plan_orders-{unit}.md"
        plan.write_text(
            f"## Task Breakdown\n\n### {unit}. Orders\n\n"
            f"## PR Breakdown\n\n1. **PR-1** - Orders. Tasks: {unit}. Depends on: none.\n"
        )
        plan.chmod(0o600)
        pub.label(1, publication_plan=str(plan), tasks=[task])
    else:
        pub.write(tasks=[task])


@pytest.mark.parametrize("label", ["", "PR-1"], ids=["plain", "PR-1"])
def test_a_completed_publication_permits_a_distinct_new_unit_with_the_same_label(publication, label):
    pub = publication
    prepare_batch(pub, "1", label)
    pub.respond([pub.pull()])
    adopted = pub.enroll()
    assert adopted["action"] == ADOPT
    prior = publication_store(pub, adopted)
    confirmed = prior.read()
    pub.run.state.unlink()
    prepare_batch(pub, "2", label)
    git(pub.run.owner.repository, "branch", PARENT)
    pub.target = replace(pub.target, head=PARENT)
    pub.slot.update(target=asdict(pub.target))
    pub.respond([])
    begun = pub.enroll()

    assert pub.initial.get("action") == INITIALIZED, pub.initial
    assert begun.get("action") == BEGUN
    assert begun["owner"] != adopted["owner"]
    assert begun["original"] != adopted["original"]
    assert_blocked(pub.read(Request.BEGIN, **cursor(adopted), **pub.files))
    assert prior.read() == confirmed
    assert confirmed.outcomes[-1].evidence.is_file()


@pytest.mark.parametrize("state", ["completed", "pending", "held"])
def test_a_replayed_or_unfinished_publication_keeps_its_reservation(publication, state):
    pub = publication
    prepare_batch(pub, "1", "")
    if state == "completed":
        pub.respond([pub.pull()])
    begun = pub.enroll()
    assert begun["action"] == (ADOPT if state == "completed" else BEGUN)
    prior = publication_store(pub, begun)
    if state == "held":
        intent, = prior.read().pending
        prior.hold(intent=intent, expected_version=prior.read().version,
                   outcome=Unresolved.AMBIGUOUS, need=Need.READBACK)
    saved = prior.read()
    prepare_batch(pub, "1" if state == "completed" else "2", "")
    assert_blocked(pub.read(Request.INITIALIZE))
    prepare_batch(pub, "1", "")
    pub.finish_gates()
    assert pub.read(Request.INSPECT)["original"] == begun["original"]
    assert prior.read() == saved


@pytest.mark.parametrize("change,number", [
    pytest.param(Change.EDIT, NUMBER + 1, id="other-edit"),
    pytest.param(Change.EDIT, None, id="null"),
    pytest.param(Change.EDIT, 0, id="zero"),
    pytest.param(Change.EDIT, -1, id="negative"),
    pytest.param(Change.EDIT, False, id="boolean"),
    pytest.param(Change.CREATE, NUMBER + 1, id="other-create"),
])
def test_a_damaged_adoption_receipt_cannot_confirm_a_different_or_missing_pull_request(publication, change, number):
    pub = publication
    if change == Change.EDIT:
        pub.edit()
    begun = pub.enroll()
    assert begun["action"] == BEGUN
    pub.respond(pub.pull() if change == Change.EDIT else [pub.pull()])
    adopted = pub.reconcile()
    assert adopted["action"] == ADOPT and adopted["number"] == NUMBER
    store = publication_store(pub, adopted)
    confirmed = store.read()
    receipt = confirmed.outcomes[-1].evidence
    original = receipt.read_bytes()
    save(receipt, json.loads(original) | {"number": number})
    pub.respond([], status=503)
    assert_blocked(pub.read(Request.INSPECT))
    assert_blocked(pub.read(Request.BEGIN, **cursor(adopted), **pub.files))
    assert store.read() == confirmed
    receipt.write_bytes(original)
    pub.respond(pub.pull() if change == Change.EDIT else [pub.pull()])
    assert pub.read(Request.INSPECT) == adopted
    assert_reads_only(pub, edit=change == Change.EDIT)


def interrupt_read(pub, enrollment, change):
    if change == Change.EDIT:
        pub.edit()
    if enrollment == Request.INITIALIZE:
        pub.read(Request.INITIALIZE)
    pub.finish_gates()
    pub.respond([], status=503)
    failed = pub.read(Request.LEGACY, **pub.files) if enrollment == Request.LEGACY else pub.begin()
    assert_blocked(failed)
    assert len(pub.calls()) == 1


def test_only_the_first_recovery_checks_github_and_adopts_the_matching_edit_while_a_second_attempt_is_held(
    publication,
):
    pub = publication
    interrupt_read(pub, Request.LEGACY, Change.EDIT)
    prepared = pub.read(Request.INSPECT)
    assert prepared["action"] == PREPARED
    retry = cursor(prepared) | pub.files
    pub.respond(pub.pull())
    with ThreadPoolExecutor(max_workers=1) as workers, socket.socket(socket.AF_UNIX) as listener:
        with pytest.MonkeyPatch.context() as patch:
            patch.chdir(pub.home)
            listener.bind("pause-read")
        listener.listen()
        listener.settimeout(10)
        first = workers.submit(pub.read, Request.BEGIN, **retry)
        connection, _ = listener.accept()
        with connection:
            (pub.home / "pause-read").unlink()
            assert_blocked(pub.read(Request.BEGIN, **retry))
            assert not first.done()
            assert len(pub.calls()) == 2
        adopted = first.result(timeout=10)

    assert adopted["action"] == ADOPT
    assert adopted["number"] == NUMBER
    assert adopted["original"] == prepared["original"]
    assert pub.read(Request.INSPECT) == adopted
    assert_blocked(pub.read(Request.BEGIN, **retry))
    assert pub.read(Request.INSPECT) == adopted
    assert len(pub.calls()) == 2
    assert_reads_only(pub, edit=True)


@pytest.mark.parametrize("enrollment", [Request.INITIALIZE, Request.LEGACY])
@pytest.mark.parametrize("change", list(Change))
@pytest.mark.parametrize("match", [False, True], ids=["absent", "match"])
def test_resumes_an_interrupted_initial_read_only_for_the_exact_unsent_draft(publication, enrollment, change, match):
    pub = publication
    interrupt_read(pub, enrollment, change)
    prepared = pub.read(Request.INSPECT)
    retry = cursor(prepared) | pub.files
    assert_blocked(pub.read(Request.LEGACY, **pub.files))
    assert_blocked(pub.read(Request.RECONCILE, **cursor(prepared)))
    assert_blocked(pub.read(Request.BEGIN, **(retry | {"expected_version": 0})))
    assert_blocked(pub.read(Request.BEGIN, **(retry | {"target": asdict(replace(pub.target, repository="org/cart"))})))
    pub.body.write_text("Different amount")
    assert_blocked(pub.read(Request.BEGIN, **retry))
    pub.body.write_text(BODY)
    pub.body.chmod(0o644)
    assert_blocked(pub.read(Request.BEGIN, **retry))
    pub.body.chmod(0o600)
    companion = pub.previous if change == Change.EDIT else pub.title
    companion.write_text("Changed companion")
    assert_blocked(pub.read(Request.BEGIN, **retry))
    companion.write_text(PREVIOUS if change == Change.EDIT else TITLE)
    assert len(pub.calls()) == 1
    pub.respond(pub.pull(body="Conflicting draft") if change == Change.EDIT else [pub.pull(body="Conflicting draft")])
    assert_blocked(pub.read(Request.BEGIN, **retry))
    conflicted = pub.read(Request.INSPECT)
    if change == Change.EDIT:
        pub.respond(pub.pull(body=BODY if match else PREVIOUS))
    else:
        pub.respond([pub.pull()] if match else [])
    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(lambda _: pub.read(Request.BEGIN, **retry), range(2)))
    actions = [reply["action"] for reply in results if reply["action"] not in HELD]
    assert actions == [ADOPT if match else BEGUN]
    assert prepared["action"] == conflicted["action"] == PREPARED
    assert not {"body_file", "title_file", "previous_body_file"}.intersection(prepared)
    current = pub.read(Request.INSPECT)
    assert current["original"] == prepared["original"]
    assert current["action"] == (ADOPT if match else PENDING)
    assert_blocked(pub.read(Request.BEGIN, **(cursor(current) | pub.files)))
    assert_blocked(pub.read(Request.LEGACY, **pub.files))
    assert_blocked(pub.read(Request.RECONCILE, **cursor(current)))
    assert_reads_only(pub, edit=change == Change.EDIT)


@pytest.mark.parametrize("change", list(Change))
def test_completes_a_partial_private_copy_only_when_the_exact_unsent_intent_survives(publication, change):
    pub = publication
    interrupt_read(pub, Request.INITIALIZE, change)
    companion = PREVIOUS if change == Change.EDIT else TITLE
    saved = next(path for path in pub.run.store.root.iterdir() if path.is_file() and path.read_bytes() == companion.encode())
    saved.unlink()
    prepared = pub.read(Request.INSPECT)
    retry = cursor(prepared) | pub.files
    if change == Change.EDIT:
        pub.respond(pub.pull(body=PREVIOUS))
    else:
        pub.respond([])
    pub.body.write_text("Replacement")
    assert_blocked(pub.read(Request.BEGIN, **retry))
    pub.body.write_text(BODY)
    result = pub.read(Request.BEGIN, **retry)

    assert result["action"] == BEGUN
    assert prepared["action"] == PREPARED
    assert_private_copy(result, "body_file", BODY, pub.home)
    assert_private_copy(result, "previous_body_file" if change == Change.EDIT else "title_file", companion, pub.home)
    assert len(pub.calls()) == 2


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
@pytest.mark.parametrize("change", list(Change))
def test_returns_the_exact_reserved_target_and_frozen_draft_to_the_coordinator(publication, change):
    pub = publication
    if change == Change.EDIT:
        pub.edit()
    first = pub.enroll()
    intent = pub.observe_failure()
    pub.body.write_text("Replaced working draft")
    pub.title.write_text("Replaced title")
    pub.previous.write_text("Different history")
    retry = pub.reconcile()

    assert first["action"] == BEGUN and retry["action"] == change
    assert pub.run.store.read().spent_operations == {(pub.run.owner.run, intent.operation)}
    targets = {"initial": first.get("target"), "retry": retry.get("target")}
    assert targets == {"initial": asdict(pub.target), "retry": asdict(pub.target)}
    for dispatch in (first, retry):
        assert_private_copy(dispatch, "body_file", BODY, pub.home)
        if change == Change.EDIT:
            assert dispatch["number"] == NUMBER
            assert_private_copy(dispatch, "previous_body_file", PREVIOUS, pub.home)
        else:
            assert_private_copy(dispatch, "title_file", TITLE, pub.home)
    assert_blocked(pub.reconcile(**cursor(retry)))


@pytest.mark.parametrize("publication", list(Client), indirect=True)
def test_adopts_a_matching_pull_request_without_requesting_another_create_or_edit_after_a_lost_response(publication):
    pub = publication
    begun = pub.enroll()
    pub.title.write_text("Changed by another unit")
    pub.body.write_text("Another publication")
    pending = pub.read(Request.INSPECT)
    repeated = pub.read(Request.BEGIN, **pub.begin_request)
    pub.respond([pub.pull()])
    adopted = pub.reconcile(**cursor(pending))
    final = pub.read(Request.INSPECT)

    assert adopted.get("action") == ADOPT
    assert adopted.get("number") == NUMBER
    assert pub.initial.get("action") == INITIALIZED
    assert pub.fresh.get("action") == FRESH and begun.get("action") == BEGUN
    assert pending.get("action") == PENDING
    assert begun["original"].startswith("publication-")
    assert begun["version"] > pub.fresh["version"]
    assert pending["original"] == begun["original"] == pub.fresh["original"]
    assert final.get("action") == ADOPT and final["number"] == NUMBER
    assert_blocked(repeated)
    assert_private_copy(begun, "body_file", BODY, pub.home)
    assert_private_copy(begun, "title_file", TITLE, pub.home)
    assert_reads_only(pub)


@pytest.mark.parametrize("goal", [GoalStatus.ACTIVE, GoalStatus.STATUS_UNKNOWN, GoalStatus.ABSENT])
@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
def test_preserves_read_only_adoption_with_a_native_goal_or_after_a_spent_retry(publication, goal):
    pub = publication
    pub.enroll()
    intent = pub.observe_failure()
    pub.run.observe(goal=goal)
    pub.run.publish(goal=goal)
    first = pub.reconcile()
    current = pub.read(Request.INSPECT)
    pub.respond([pub.pull()])
    late = pub.reconcile(**cursor(current))

    assert late.get("action") == ADOPT
    assert late.get("number") == NUMBER
    snapshot = pub.run.store.read()
    assert intent not in snapshot.pending
    assert any(outcome.intent == intent for outcome in snapshot.outcomes)
    if goal == GoalStatus.ABSENT:
        assert first.get("action") == Change.CREATE
        assert snapshot.spent_operations == {(pub.run.owner.run, intent.operation)}
    else:
        assert_blocked(first)
        assert not snapshot.spent_operations


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
@pytest.mark.parametrize("outcome,need", [
    (Unresolved.AMBIGUOUS, Need.READBACK), (Unresolved.EXHAUSTED, Need.USER_INPUT),
])
def test_an_uncertain_or_exhausted_publication_saves_its_hold_until_a_verified_match(publication, outcome, need):
    pub = publication
    pub.enroll()
    intent = pub.observe_failure()
    if outcome == Unresolved.EXHAUSTED:
        retry = pub.reconcile()
        assert retry["action"] == Change.CREATE
        pub.bound = cursor(retry)
    else:
        pub.respond([], status=503)
    before = pub.run.store.read()
    assert not before.needs
    assert_blocked(pub.reconcile())
    held = pub.run.store.read()
    assert held.needs == (PendingNeed(intent, outcome, need),)
    assert held.pending == {intent}
    assert held.spent_operations == before.spent_operations
    assert held.version > before.version
    assert json.loads((pub.run.folder / "current.json").read_text())["version"] == held.version
    pub.respond([pub.pull()])
    adopted = pub.reconcile(**cursor(pub.read(Request.INSPECT)))
    assert adopted["action"] == ADOPT and adopted["number"] == NUMBER
    confirmed = pub.run.store.read()
    assert not confirmed.pending and not confirmed.needs
    assert confirmed.spent_operations == before.spent_operations
    assert confirmed.outcomes[-1].intent == intent
    assert_reads_only(pub)


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
def test_requests_one_safe_authorized_create_retry_after_temporary_failure_and_confirmed_absence(publication):
    pub = publication
    pub.enroll()
    intent = pub.observe_failure()
    pub.title.unlink()
    pub.body.unlink()
    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(lambda _: pub.reconcile(), range(2)))
    dispatches = [result for result in (first, second) if result.get("action") == Change.CREATE]
    assert len(dispatches) == 1
    assert_blocked(second if first == dispatches[0] else first)

    inspected = pub.read(Request.INSPECT)
    replay = pub.reconcile(**cursor(inspected))
    assert_blocked(replay)
    assert_private_copy(dispatches[0], "title_file", TITLE, pub.home)
    assert_private_copy(dispatches[0], "body_file", BODY, pub.home)
    snapshot = pub.run.store.read()
    assert snapshot.spent_operations == {(pub.run.owner.run, intent.operation)}
    assert snapshot.pending == {intent}
    assert_reads_only(pub)


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
def test_requests_one_body_edit_for_a_separately_authorized_update(publication):
    pub = publication
    pub.read(Request.INITIALIZE)
    pub.finish_gates()
    pub.edit()
    begun = pub.begin()
    pub.observe_failure()
    pub.previous.write_text("Replacement history")
    pub.body.write_text("Different draft")
    retry = pub.reconcile()
    current = pub.read(Request.INSPECT)
    spent = pub.reconcile(**cursor(current))
    pub.respond(pub.pull())
    adopted = pub.reconcile(**cursor(pub.read(Request.INSPECT)))

    assert retry.get("action") == Change.EDIT
    assert retry["number"] == NUMBER and "title_file" not in retry
    assert begun["action"] == BEGUN
    assert_private_copy(retry, "body_file", BODY, pub.home)
    assert_blocked(spent)
    assert adopted.get("action") == ADOPT and adopted["number"] == NUMBER
    assert_reads_only(pub, edit=True)


class Fault(str, Enum):
    REVISION = "revision"
    HEAD = "head"
    BASE = "base"
    REPOSITORY = "repository"
    TITLE = "title"
    BODY = "body"
    DUPLICATE = "duplicate"
    MISSING = "missing draft"
    PARTIAL = "incomplete target"
    STALE = "stale"
    UNDATED = "no date"
    CACHED = "cached"
    MORE = "additional page"
    DENIED = "denied"
    UNAVAILABLE = "unavailable"
    INVALID = "malformed"
    CLOSED = "closed"


def failed_read(pub, fault):
    request = pub.pull()
    head = request["head"]
    if fault == Fault.MISSING:
        del request["draft"]
    if fault == Fault.PARTIAL:
        del head["sha"]
    conflicts = {
        Fault.REVISION: dict(head=head | {"sha": "f" * 40}),
        Fault.HEAD: dict(head=head | {"ref": "feature/invoices"}),
        Fault.BASE: dict(base=request["base"] | {"ref": "release"}),
        Fault.REPOSITORY: dict(head=head | {"repo": {"full_name": "fork/orders"}}),
        Fault.TITLE: dict(title="Another draft"),
        Fault.BODY: dict(body=BODY.rstrip()),
        Fault.CLOSED: dict(state="closed"),
    }
    if fault in conflicts:
        pub.respond([request | conflicts[fault]])
    elif fault == Fault.DUPLICATE:
        pub.respond([request, pub.pull(number=NUMBER + 1)])
    elif fault == Fault.STALE:
        old = formatdate(time.time() - OLD_RESPONSE_SECONDS, usegmt=True)
        pub.respond([], headers=f"Date: {old}\r\n", dated=False)
    elif fault == Fault.UNDATED:
        pub.respond([], dated=False)
    elif fault == Fault.CACHED:
        pub.respond([], headers="Age: 3600\r\n")
    elif fault == Fault.MORE:
        pub.respond([], headers='Link: <https://api.github.com/repos/shop/orders/pulls?page=2>; rel="next"\r\n')
    elif fault in (Fault.UNAVAILABLE, Fault.DENIED):
        pub.respond([], status=503 if fault == Fault.UNAVAILABLE else 403)
    elif fault == Fault.INVALID:
        pub.respond("[{")
    else:
        pub.respond([request])


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
@pytest.mark.parametrize("fault", list(Fault))
def test_blocks_dispatch_for_conflicting_or_unknown_results_even_after_a_normal_stop(publication, fault):
    pub = publication
    pub.enroll()
    intent = pub.observe_failure()
    failed_read(pub, fault)
    client = pub.run.owner.client
    hook = pub.run.installed / PREFIX / "hooks" / REPLAY["HOOK"]
    payload = dict(hook_event_name=REPLAY["STOP"], session_id=SESSION, cwd=pub.run.owner.repository,
                   stop_hook_active=False, background_tasks=[], session_crons=[], turn_id="turn-5")
    stop = pub.execute([hook, "--client", client, "--version", REPLAY["VERSIONS"][client]], payload)
    result = pub.reconcile()
    after = pub.read(Request.INSPECT)

    assert_blocked(result)
    assert stop.get("decision") != REPLAY["BLOCK"]
    assert after.get("action") in (PENDING, Action.HOLD)
    assert intent in pub.run.store.read().pending
    assert not pub.run.store.read().spent_operations
    assert_reads_only(pub)


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
@pytest.mark.parametrize("initial,later", [
    ({"has_denial": True}, {}), ({"foreign": True}, {}), ({"has_budget": False}, {}),
    ({"has_native_retry": True}, {}), ({"goal": GoalStatus.UNKNOWN}, {}),
    ({"is_authorized": False}, {}), ({}, {"has_denial": True}), ({}, {"revoke": True}),
], ids=["denial", "another window", "out of budget", "native retry", "unknown goal",
        "withdrawn permission", "late denial", "approval lost"])
def test_rechecks_the_owner_and_permission_before_giving_out_the_frozen_write(publication, initial, later):
    pub = publication
    pub.enroll()
    intent = pub.observe_failure()
    pub.run.observe(later=later, **initial)
    refused = pub.reconcile()

    assert_blocked(refused)
    expected = {(pub.run.owner.run, intent.operation)} if later else set()
    assert pub.run.store.read().spent_operations == expected


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
@pytest.mark.parametrize("facts", [
    {"cause": Cause.PERMANENT}, {"can_repeat": False}, {"is_within_deadline": False},
    {"operation": FOREIGN.operation}, {"cause": Cause.UNKNOWN},
], ids=["permanent", "unsafe", "expired", "other publication", "unverified"])
def test_rejects_an_unverified_or_foreign_retry_even_when_the_target_is_empty(publication, facts):
    pub = publication
    pub.enroll()
    pub.observe_failure(**facts)

    reply = pub.reconcile()

    assert_blocked(reply)
    assert not pub.run.store.read().spent_operations


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
@pytest.mark.parametrize("new_body", ["changed on server", PREVIOUS])
def test_rechecks_the_exact_prior_body_and_never_spends_a_create_permission_on_an_edit(publication, new_body):
    pub = publication
    pub.read(Request.INITIALIZE)
    pub.finish_gates()
    pub.edit()
    pub.begin()
    intent = pub.observe_failure()
    pub.respond(pub.pull(body=new_body))
    if new_body == PREVIOUS:
        version = pub.run.store.read().version
        pub.run.store.begin(intent=FOREIGN, expected_version=version)
        pub.run.publish()
        pub.run.failure(operation=FOREIGN.operation)
    rejected = pub.reconcile()

    assert_blocked(rejected)
    assert intent in pub.run.store.read().pending
    assert not pub.run.store.read().spent_operations


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
def test_never_changes_the_approved_create_into_an_edit_when_a_different_body_is_found(publication):
    pub = publication
    pub.enroll()
    pub.observe_failure()
    pub.respond([pub.pull(body=PREVIOUS)])
    conflict = pub.reconcile()
    pub.edit()
    substituted = pub.reconcile()
    pub.respond(pub.pull(number=NUMBER + 1))
    renumbered = pub.reconcile(number=NUMBER + 1)

    assert_blocked(conflict)
    assert_blocked(substituted)
    assert_blocked(renumbered)
    assert not pub.run.store.read().spent_operations


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
def test_refuses_a_different_slot_or_payload_and_spends_nothing_on_a_stale_request(publication):
    pub = publication
    pub.enroll()
    pub.observe_failure()
    other = asdict(replace(pub.target, head="feature/invoices"))
    old_owner = asdict(replace(pub.run.owner, run="earlier"))
    attempts = [pub.reconcile(target=other), pub.reconcile(original=FOREIGN.original),
                pub.reconcile(owner=old_owner), pub.reconcile(expected_version=pub.fresh.get("version")),
                pub.reconcile(layer="8"), pub.reconcile(number=NUMBER), pub.reconcile(client=Client.CLAUDE)]
    pub.body.write_text("substituted content")
    attempts.append(pub.reconcile(body_file=str(pub.body)))
    pub.write(slug="another-delivery")
    attempts.append(pub.reconcile())

    for reply in attempts:
        assert_blocked(reply)
    assert not pub.run.store.read().spent_operations


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
def test_preserves_the_charge_if_the_last_authoritative_read_changes_under_the_same_owner(publication):
    pub = publication
    pub.enroll()
    intent = pub.observe_failure()
    pub.respond([], [pub.pull(body="Late conflicting draft")])
    setup_reads = len(pub.calls())
    assert setup_reads == 1
    refused = pub.reconcile()

    assert_blocked(refused)
    assert len(pub.calls()) - setup_reads == 2
    assert pub.run.store.read().spent_operations == {(pub.run.owner.run, intent.operation)}


@pytest.mark.parametrize("checkout", ["production"], indirect=True)
def test_does_not_turn_missing_live_authority_or_a_claim_in_the_request_into_a_retry(publication):
    pub = publication
    first = pub.enroll()
    manual = pub.reconcile()
    claimed = pub.reconcile(is_authorized=True, cause=Cause.TEMPORARY, can_repeat=True,
                            is_within_deadline=True, goal=GoalStatus.ABSENT, success=True)

    assert_blocked(manual)
    assert_blocked(claimed)
    assert first.get("action") == BEGUN
    assert_reads_only(pub)


ENROLLMENT_CLIENT = """
import fcntl
import os
from pathlib import Path
import runpy
import socket
import sys

boundary, root = sys.argv[1:3]
checkpoints = Path(root)
sys.argv = sys.argv[3:]
repository = Path.cwd()
os.chdir(Path.home())
channel = socket.socket(socket.AF_UNIX)
channel.settimeout(8)
channel.connect("enrollment")
os.chdir(repository)

def pause_at_binding(operation):
    def observed(descriptor, *args):
        operation(descriptor, *args)
        status = os.fstat(descriptor)
        if any(os.path.samestat(status, path.stat()) for path in checkpoints.glob("binding-*.record")):
            channel.sendall(b"B")
            channel.recv(1)
    return observed

if boundary == "fsync":
    os.fsync = pause_at_binding(os.fsync)
else:
    fcntl.flock = pause_at_binding(fcntl.flock)
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def competing_enrollments(pub):
    request = dict(action=Request.LEGACY) | pub.slot | pub.files
    with ThreadPoolExecutor(max_workers=2) as workers, ExitStack() as sockets:
        listener = sockets.enter_context(socket.socket(socket.AF_UNIX))
        with pytest.MonkeyPatch.context() as patch:
            patch.chdir(pub.home)
            listener.bind("enrollment")
        listener.listen()
        listener.settimeout(8)

        def enroll(boundary):
            args = ["-c", ENROLLMENT_CLIENT, boundary, pub.run.store.root, pub.script, pub.run.state]
            reply = workers.submit(pub.execute, args, request)
            channel, _ = listener.accept()
            sockets.enter_context(channel)
            channel.settimeout(8)
            return reply, channel

        first, creator = enroll("fsync")
        assert creator.recv(1) == b"B"
        second, competitor = enroll("flock")
        assert competitor.recv(1) in (b"B", b"")
        assert not first.done()
        creator.close()
        adopted = first.result(timeout=10)
        competitor.close()
        return adopted, second.result(timeout=10)


def test_first_legacy_enrollment_adopts_the_matching_edit_when_another_enrollment_arrives_during_setup(publication):
    pub = publication
    pub.edit()
    pub.finish_gates()
    pub.respond(pub.pull())
    adopted, competing = competing_enrollments(pub)

    assert adopted["action"] == ADOPT
    assert adopted["number"] == NUMBER
    assert competing["action"] == Action.HOLD
    assert_blocked(competing)
    assert pub.read(Request.INSPECT) == adopted
    assert len(pub.calls()) == 1
    assert_reads_only(pub, edit=True)


@pytest.mark.parametrize("checkout", ["production"], indirect=True)
@pytest.mark.parametrize("response", [[], "matched", "different", "unknown"])
def test_allows_one_manual_legacy_reservation_only_after_independent_readback(publication, response):
    pub = publication
    pub.finish_gates()
    resumed = pub.read(Request.INITIALIZE)
    unauthorized = pub.read(Request.INSPECT)
    if response == "matched":
        pub.respond([pub.pull()])
    elif response == "different":
        pub.respond([pub.pull(body="Another coordinator's work")])
    elif response == "unknown":
        pub.respond([], status=503)
    legacy = pub.read(Request.LEGACY, **pub.files)
    replay = pub.read(Request.LEGACY, **pub.files)
    automatic = pub.read(Request.RECONCILE, **cursor(legacy))

    assert_blocked(resumed)
    assert_blocked(unauthorized)
    if response == []:
        assert legacy.get("action") == BEGUN
        assert_blocked(replay)
        assert_blocked(automatic)
    elif response == "matched":
        assert legacy.get("action") == ADOPT and legacy.get("number") == NUMBER
    else:
        assert_blocked(legacy)
        assert_blocked(replay)
        assert_blocked(automatic)


@pytest.mark.parametrize("checkout", ["production"], indirect=True)
@pytest.mark.parametrize("defect", [
    {"batch_base_sha": "a" * 40}, {"version": 3}, {"gate_dispatches": 1}, {"review_gate_dispatches": 1},
    {"attempts": [dict(task=UNIT, result="pass")]}, {"start_sha": "unknown"}, {"pr": {"wanted": False}},
    {"tasks": [dict(id=UNIT, status="done", depends_on=[])]},
])
def test_rejects_initialization_on_a_resume_or_when_the_pull_request_is_disabled(publication, defect):
    pub = publication
    pub.write(**defect)
    result = pub.read(Request.INITIALIZE)
    pub.finish_gates()
    lookup = pub.read(Request.INSPECT)

    assert_blocked(result)
    assert_blocked(lookup)


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
@pytest.mark.parametrize("change", [
    pytest.param({"extra": "unexpected"}, id="extra-field"),
    pytest.param({"unit": "6"}, id="different-unit"),
    pytest.param({"linked": 1}, id="numeric-link"),
])
def test_a_changed_linked_publication_binding_cannot_authorize_another_draft_for_the_same_target(publication, change):
    pub = publication
    begun = pub.enroll()
    assert begun["action"] == BEGUN
    binding, = pub.run.store.root.glob("binding-*.record")
    saved = json.loads(binding.read_text())
    save(binding, saved | change)
    pub.body.write_text("Revised order evidence")
    assert_publication_held(pub, begun, binding, saved)


def publication_store(pub, begun):
    owner = Owner(**(begun["owner"] | {"client": Client(begun["owner"]["client"])}))
    return Checkpoint(pub.run.store.root, owner)


@pytest.mark.parametrize("checkout", ["production"], indirect=True)
@pytest.mark.parametrize("defect", ["different-run", "numeric-link", "numeric-stack", "legacy-to-initialize"])
def test_a_changed_coordinator_binding_cannot_authorize_another_draft_for_the_same_target(publication, defect):
    pub = publication
    if defect == "legacy-to-initialize":
        pub.finish_gates()
        begun = pub.read(Request.LEGACY, **pub.files)
    else:
        begun = pub.enroll()
    assert begun["action"] == BEGUN
    binding, = pub.run.store.root.glob("binding-*.record")
    saved = json.loads(binding.read_text())
    if defect == "different-run":
        other = replace(publication_store(pub, begun).owner, run="a" * 64)
        Checkpoint(pub.run.store.root, other).start(is_new_run=True)
        save(binding, saved | {"owner": asdict(other)})
    elif defect == "numeric-link":
        save(binding, saved | {"linked": 0})
    elif defect == "numeric-stack":
        stack = saved["scope"]["stack"] | {"wanted": 0}
        save(binding, saved | {"scope": saved["scope"] | {"stack": stack}})
    else:
        save(binding, saved | {"mode": Request.INITIALIZE})
    assert_publication_held(pub, begun, binding, saved)


def assert_publication_held(pub, begun, binding, saved):
    store = publication_store(pub, begun)
    before = store.read(), pub.calls()
    inspected = pub.read(Request.INSPECT)
    repeated = pub.read(Request.INSPECT)
    attempt = pub.read(Request.BEGIN, **cursor(repeated), **pub.files)
    save(binding, saved)
    restored = pub.read(Request.INSPECT)

    assert_blocked(inspected)
    assert_blocked(repeated)
    assert_blocked(attempt)
    assert restored["action"] == PENDING
    assert restored["original"] == begun["original"] and restored["owner"] == begun["owner"]
    assert (store.read(), pub.calls()) == before


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
def test_preserves_replay_protection_if_a_known_checkpoint_disappears(publication):
    pub = publication
    pub.enroll()
    pub.observe_failure()
    pub.reconcile()
    (pub.run.store.root / f"{pub.run.owner.run}.json").unlink()
    pub.write(**workflow(pub.target.revision))
    reset = pub.read(Request.INITIALIZE)
    pub.finish_gates()
    upgrade = pub.read(Request.LEGACY, **pub.files)
    retry = pub.reconcile()

    assert_blocked(reset)
    assert_blocked(upgrade)
    assert_blocked(retry)


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
def test_refuses_reentry_after_draft_loss_or_rollback_without_rebuilding_from_mutable_inputs(publication):
    pub = publication
    begun = pub.enroll()
    pub.observe_failure()
    if begun.get("body_file"):
        frozen = Path(begun["body_file"])
        assert frozen.resolve().is_relative_to(pub.home / PRIVATE_STATE)
        frozen.unlink()
    missing = pub.reconcile()
    (pub.home / PRIVATE_STATE / APPROVAL).unlink()
    revoked = pub.read(Request.BEGIN, **pub.begin_request)

    assert_blocked(missing)
    assert_blocked(revoked)
    assert not pub.run.store.read().spent_operations


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
def test_preserves_a_pending_layer_and_allows_a_distinct_authorized_stack_layer(publication):
    pub = publication
    other = "6"
    first = pub.workflow["tasks"][0] | {"branch": HEAD}
    second = first | {"id": other, "branch": "feature/invoices", "depends_on": [UNIT]}
    git(pub.run.owner.repository, "branch", second["branch"])
    pub.write(tasks=[first, second], stack=dict(wanted=True, order=[UNIT, other], refused=""))
    pub.read(Request.INITIALIZE)
    pub.write(phase="tails", tasks=[task | {"status": "done"} for task in (first, second)],
              batch_base_sha=pub.workflow["start_sha"])
    pub.slot["layer"] = UNIT
    first_response = pub.begin()
    first_slot = pub.slot.copy()
    pub.slot.update(layer=other, target=asdict(replace(pub.target, head=second["branch"], base=HEAD)))
    second_response = pub.begin()
    foreign = pub.reconcile(**cursor(first_response))
    pub.slot = first_slot
    resumed = pub.read(Request.INSPECT)

    assert second_response.get("action") == BEGUN
    assert first_response["original"] != second_response["original"]
    assert first_response["owner"] == second_response["owner"]
    assert_blocked(foreign)
    assert resumed.get("action") == PENDING and resumed["original"] == first_response["original"]


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
def test_never_routes_reserved_publication_keys_through_the_generic_task_loop(publication):
    pub = publication
    pub.write(attempts=[dict(task=UNIT, result="fail", signature="interrupted")])
    denied = pub.run.loop("begin", FOREIGN)
    before = pub.run.store.read()
    if FOREIGN not in before.pending:
        pub.run.store.begin(intent=FOREIGN, expected_version=before.version)
        pub.run.publish()
    pub.run.failure(operation=FOREIGN.operation)
    receipt = pub.run.store.root / "unrelated.receipt"
    receipt.write_text("unrelated evidence")
    receipt.chmod(0o600)
    save(pub.home / "verified", dict(owner=asdict(pub.run.owner), intent=asdict(FOREIGN),
                                    step="false-success", evidence=str(receipt)))
    before_retry = pub.run.store.read()
    retry = pub.run.loop("retry", FOREIGN)
    confirmed = pub.run.loop("confirm", FOREIGN)

    assert denied.get("action") == Action.HOLD
    assert retry.get("action") == Action.HOLD
    assert confirmed.get("action") == Action.HOLD
    assert pub.run.store.read() == before_retry


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
def test_keeps_unrelated_checks_eligible_when_a_publication_needs_readback(publication):
    pub = publication
    pub.enroll()
    intent = pub.observe_failure()
    pub.respond([], status=503)
    uncertain = pub.reconcile()
    pub.write(phase="tasks", tasks=[dict(id=UNIT, status="pending", depends_on=[])],
              attempts=[dict(task=UNIT, result="fail", signature="interrupted")])
    independent = pub.run.loop("begin", REPLAY["OTHER"])

    assert_blocked(uncertain)
    assert independent.get("action") == "begun"
    assert pub.run.store.read().pending == {intent, REPLAY["OTHER"]}


@pytest.mark.parametrize("checkout", ["production"], indirect=True)
def test_keeps_the_original_create_spent_when_the_coordinator_authorizes_a_subsequent_body_change(publication):
    pub = publication
    create = pub.enroll()
    pub.respond([pub.pull()])
    adopted = pub.reconcile()
    pub.edit()
    pub.previous.write_text(BODY)
    pub.body.write_text(PREVIOUS)
    pub.respond(pub.pull())
    update = pub.begin()
    pub.respond(pub.pull(body=PREVIOUS))
    completed = pub.reconcile()
    pub.slot = dict(client=pub.run.owner.client, kind=Change.CREATE, target=asdict(pub.target))
    pub.files = dict(title_file=str(pub.title), body_file=str(pub.body))
    pub.respond([])
    replay = pub.read(Request.BEGIN, **pub.files, **cursor(create))

    assert update.get("action") == BEGUN
    assert create["original"] != update["original"]
    assert adopted.get("action") == completed.get("action") == ADOPT
    assert_private_copy(update, "body_file", PREVIOUS, pub.home)
    assert_blocked(replay)


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
def test_preserves_an_existing_reservation_when_setup_or_the_first_command_is_repeated(publication):
    pub = publication
    pristine = pub.run.state.read_bytes()
    begun = pub.enroll()
    intent = pub.observe_failure()
    prior = pub.run.store.read()
    pub.run.state.write_bytes(pristine)
    resumed = pub.read(Request.INITIALIZE)
    pub.finish_gates()
    replay = pub.read(Request.BEGIN, **pub.begin_request)
    migrated = pub.read(Request.LEGACY, **pub.files)
    current = pub.read(Request.INSPECT)

    assert_blocked(resumed)
    assert_blocked(replay)
    assert_blocked(migrated)
    assert current.get("action") == PENDING
    assert current["original"] == begun["original"] == intent.original
    assert current["owner"] == begun["owner"]
    assert pub.run.store.read() == prior


@pytest.mark.parametrize("checkout", ["controlled"], indirect=True)
def test_withholds_a_create_when_another_intent_owns_the_saved_retry_or_the_authorization_key_is_missing(publication):
    pub = publication
    pub.enroll()
    intent = pub.observe_failure()
    absent_key = pub.reconcile(original=None)
    missing_owner = pub.reconcile(owner=None)
    foreign_decision = pub.reconcile(operation=FOREIGN.operation, action_override=Action.RETRY)
    pub.respond([], status=503)
    unavailable = pub.reconcile()

    for result in (absent_key, missing_owner, foreign_decision, unavailable):
        assert_blocked(result)
    assert intent in pub.run.store.read().pending
    assert not pub.run.store.read().spent_operations
