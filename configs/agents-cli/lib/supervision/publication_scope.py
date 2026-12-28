from dataclasses import asdict, dataclass, replace
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess

from . import live
from .activation import STATE_ROOT, is_active
from .checkpoint import (
    Checkpoint, Snapshot, _CREATE_FLAGS, _MAX_RECORD_BYTES, _identifier, _private_file, _private_root, _unique_fields,
)
from .decision import Client, Owner, authority_veto
from .effects import Target
from .publication_plan import publication_parents
from .recovery import check_link, current_owners, require
from .session import INVALID, Session, decode_owner, linked_session


ROOT = STATE_ROOT / "checkpoints"
COORDINATOR = "coordinator"


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def read_private(path: Path, *, plan: bool = False) -> str:
    require(path.is_absolute() and ".." not in path.parts, "absolute_path_required")
    with _private_file(directory=None, name=str(path)) as descriptor:
        if plan:
            require(stat.S_IMODE(os.fstat(descriptor).st_mode) == 0o600, "private_plan_required")
        with os.fdopen(descriptor, "rb", closefd=False) as stream:
            content = stream.read(_MAX_RECORD_BYTES + 1)
    require(len(content) <= _MAX_RECORD_BYTES, "file_too_large")
    return content.decode()


def freeze(name: str, content: str) -> Path:
    with _private_root(ROOT) as directory:
        flags = os.O_WRONLY | _CREATE_FLAGS
        with _private_file(directory=directory, name=_identifier(name), flags=flags) as descriptor:
            with os.fdopen(descriptor, "wb", closefd=False) as stream:
                stream.write(content.encode())
                stream.flush()
                os.fsync(descriptor)
        os.fsync(directory)
    return ROOT / name


def git(*args: str) -> str:
    result = subprocess.run(
        ["/usr/bin/git", "--no-replace-objects", *args], env={}, check=True,
        stdin=subprocess.DEVNULL, capture_output=True, timeout=1,
    )
    return result.stdout.decode().strip()


def _revision(head: str) -> str:
    git("check-ref-format", f"refs/heads/{head}")
    return git("show-ref", "--verify", "--hash", f"refs/heads/{head}")


def _task_keys(tasks: list) -> list[str]:
    require(type(tasks) is list and bool(tasks), "tasks_unavailable")
    units = [_identifier(task["id"]) for task in tasks]
    require(len(set(units)) == len(units), "duplicate_task")
    return units


def _require_pristine(state: dict) -> None:
    require(state["phase"] == "tasks" and state["batch_base_sha"] == "", "use_legacy_readback")
    require(state["attempts"] == [] and state["quality_gate"]["reports"] == [], "prior_progress")
    for field in ("gate_dispatches", "review_gate_dispatches"):
        require(type(state[field]) is int and state[field] == 0, "prior_gate")
    require(all(task["status"] == "pending" for task in state["tasks"]), "prior_task")
    require(state["start_sha"] == git("rev-parse", "--verify", "HEAD^{commit}"), "start_revision_changed")


def _scope(*, path: Path, state: dict, client: Client) -> dict:
    require(state["version"] == 4 and state["pr"]["wanted"] is True, "publication_disabled_or_old_workflow")
    require(bool(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", state["start_sha"])), "invalid_start_revision")
    session = _identifier(state["session_id"])
    label = state["pr_label"]
    require(label == "" or re.fullmatch(r"PR-[1-9][0-9]*", label), "invalid_pr_label")
    suffix = "_pr" + label[3:] if label else ""
    require(path.name == f"implement_{session}{suffix}.json", "workflow_filename_mismatch")
    require(git("rev-parse", "--show-toplevel") == str(Path.cwd()), "enter_workflow_repository")
    return dict(client=client, session=session, repository=str(Path.cwd()), path=str(path),
                slug=state["slug"], label=label, start=state["start_sha"], base=state["base"],
                tasks=_task_keys(state["tasks"]), stack=state["stack"])


def _coordinator(scope: dict) -> Owner:
    return Owner(scope["client"], scope["repository"], scope["session"], COORDINATOR, digest(scope))


def _expected_binding(*, scope: dict, session: Session | None, mode: str) -> dict:
    require(mode in ("initialize", "legacy"), "invalid_enrollment")
    owner = session.owner if session else _coordinator(scope)
    unit = session.current["unit"] if session else scope["tasks"][0]
    return dict(owner=asdict(owner), linked=session is not None, unit=unit, scope=scope, mode=mode)


def _enroll(*, scope: dict, session: Session | None, path: Path) -> None:
    if session is None:
        Checkpoint(ROOT, _coordinator(scope)).start(is_new_run=True)
        return
    session.read()
    owners = current_owners(session.owner)
    check_link(session=session, owners=owners)
    require(live.workflow_path(session.owner) == path, "workflow_mismatch")
    require(session.owner.repository == scope["repository"], "repository_mismatch")
    require(authority_veto(owner=session.owner, state=owners.state) is None, "owner_unavailable")


@dataclass(frozen=True)
class Run:
    state: dict
    binding: dict
    allows_new_drafts: bool
    path: Path
    store: Checkpoint
    session: Session | None
    parents: tuple[str, ...]

    @property
    def owner(self) -> Owner:
        return self.store.owner

    def read(self) -> Snapshot:
        return self.session.read() if self.session else self.store.read()

    def publish(self, snapshot: Snapshot) -> "Run":
        session = self.session.publish(snapshot) if self.session else None
        require(is_active() and self.store.read() == snapshot, "approval_or_record_changed")
        return replace(self, session=session)


def _binding_name(client: Client, session: str, label: str) -> str:
    identity = digest([client, session, label])
    return f"binding-{identity}.record"


def _read_binding(path: Path) -> tuple[dict, bool]:
    binding = json.loads(read_private(path), object_pairs_hook=_unique_fields)
    try:
        enrolled = read_private(ROOT / f"{path.name}.digest")
    except FileNotFoundError:
        return binding, False
    require(enrolled == digest(binding), "binding_changed")
    return binding, True


def _binding(*, scope: dict, session: Session | None, path: Path, action: str) -> tuple[dict, bool]:
    name = _binding_name(scope["client"], scope["session"], scope["label"])
    with _private_root(ROOT) as directory:
        fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action in ("initialize", "legacy"):
            require(not (ROOT / name).exists(), "already_enrolled")
            binding = _expected_binding(scope=scope, session=session, mode=action)
            _enroll(scope=scope, session=session, path=path)
            freeze(f"{name}.digest", digest(binding))
            freeze(name, json.dumps(binding))
            return binding, True
        binding, pinned = _read_binding(ROOT / name)
        expected = _expected_binding(scope=scope, session=session, mode=binding["mode"])
        require(digest(binding) == digest(expected), "workflow_changed")
        return expected, pinned


def _bound_coordinator(*, path: Path, client: Client, session: str, repository: str) -> tuple[str, Owner] | None:
    binding, _ = _read_binding(path)
    scope = binding["scope"]
    identity = (scope["client"], scope["session"], scope["repository"])
    if identity != (client, session, repository) or binding["linked"] is True:
        return None
    require(binding["linked"] is False, "invalid_link")
    label = scope["label"]
    require(label == "" or re.fullmatch(r"PR-[1-9][0-9]*", label), "invalid_pr_label")
    require(path.name == _binding_name(client, session, label), "binding_changed")
    owner = decode_owner(binding["owner"])
    require(owner == _coordinator(scope), "coordinator_changed")
    return label, owner


def _coordinator_owners(*, client: Client, session: str, repository: str) -> dict[str, Owner]:
    owners = {}
    for path in sorted(ROOT.glob("binding-*.record")):
        try:
            match = _bound_coordinator(path=path, client=client, session=session, repository=repository)
        except INVALID:
            continue
        if match is not None:
            label, owner = match
            owners[label] = owner
    return owners


def _has_unbound_coordinator(*, client: Client, session: str, repository: str, known_runs: set[str]) -> bool:
    for path in ROOT.glob("*.json"):
        if path.stem in known_runs or not re.fullmatch(r"[0-9a-f]{64}", path.stem):
            continue
        owner = Owner(client, repository, session, COORDINATOR, path.stem)
        try:
            Checkpoint(ROOT, owner).read()
        except INVALID:
            continue
        return True
    return False


@dataclass(frozen=True)
class CoordinatorReport:
    records: dict[str, Snapshot]
    needs_verification: bool


def coordinator_snapshots(*, client: Client, session: str, repository: str) -> CoordinatorReport:
    records = {}
    needs_verification = False
    with _private_root(ROOT) as directory:
        fcntl.flock(directory, fcntl.LOCK_SH | fcntl.LOCK_NB)
        owners = _coordinator_owners(client=client, session=session, repository=repository)
        for label, owner in owners.items():
            try:
                snapshot = Checkpoint(ROOT, owner).read()
            except INVALID:
                needs_verification = True
                continue
            if snapshot.pending or snapshot.outcomes:
                records[label] = snapshot
        if not needs_verification:
            known_runs = {owner.run for owner in owners.values()}
            needs_verification = _has_unbound_coordinator(
                client=client, session=session, repository=repository, known_runs=known_runs,
            )
    return CoordinatorReport(records, needs_verification)


def _parent_branches(scope: dict, state: dict) -> tuple[str, ...]:
    if not scope["label"]:
        return ()
    path = Path(state["publication_plan"])
    parents = publication_parents(content=read_private(path, plan=True), label=scope["label"], tasks=scope["tasks"])
    scope.update(publication_plan=str(path), parents=list(parents))
    return tuple(parents.values())


def open_run(*, path: Path, client: Client, action: str) -> Run:
    require(is_active(), "approval_required")
    state = json.loads(read_private(path), object_pairs_hook=_unique_fields)
    scope = _scope(path=path, state=state, client=client)
    parents = _parent_branches(scope, state)
    if action == "initialize":
        _require_pristine(state)
    else:
        require(state["phase"] == "tails" and state["batch_base_sha"], "finish_gates")
        require(all(task["status"] == "done" for task in state["tasks"]), "unfinished_tasks")
    session = linked_session(client, scope["session"])
    binding, pinned = _binding(scope=scope, session=session, path=path, action=action)
    store = Checkpoint(ROOT, decode_owner(binding["owner"]))
    allows_new_drafts = pinned and binding["mode"] == "initialize"
    return Run(state, binding, allows_new_drafts, path, store, session, parents)


def _base_branch(base: dict) -> str:
    if base["branch_override"] is not None:
        return base["branch_override"]
    ref = base["ref"]
    if not ref.startswith("refs/") and "/" in ref:
        require(not ref.startswith("-"), "invalid_base")
        ref = git("rev-parse", "--symbolic-full-name", "--verify", ref)
        require(ref.startswith(("refs/remotes/origin/", "refs/heads/")), "resolve_base_branch")
    return ref.removeprefix("refs/remotes/origin/").removeprefix("refs/heads/")


def _verified_base(run: Run, target: Target) -> str:
    if not run.parents:
        return _base_branch(run.state["base"])
    for branch in run.parents:
        local = _revision(branch)
        remote = git("show-ref", "--verify", "--hash", f"refs/remotes/origin/{branch}")
        require(local == remote, "parent_branch_changed")
        git("merge-base", "--is-ancestor", local, target.revision)
    return run.parents[0]


def select_unit(*, run: Run, target: Target, layer: str | None) -> str:
    state = run.state
    gate = state["quality_gate"]
    require(gate.get("publication_gate", "clear") == "clear", "verify_publication_gate")
    require(_revision(target.head) == target.revision, "verify_branch_and_revision")
    base = _verified_base(run, target)
    unit = state["pr_label"] or run.binding["unit"]
    if state["stack"]["wanted"] is True:
        branches = {task["id"]: task["branch"] for task in state["tasks"]}
        order = state["stack"]["order"]
        require(set(order) == set(branches) and len(order) == len(branches), "stack_order_invalid")
        require(layer in order and target.head == branches[layer], "stack_layer_mismatch")
        index = order.index(layer)
        base = branches[order[index - 1]] if index else base
        unit = layer
    else:
        require(layer is None, "unexpected_layer")
        require(state["worktree"]["branch"] in ("", target.head), "branch_changed")
    require(target.base == base, "verify_base_branch")
    return unit
