from dataclasses import asdict, dataclass
import json
from pathlib import Path
import secrets
import subprocess

from .activation import is_active
from .checkpoint import CheckpointError, Intent, Snapshot
from .decision import Action, Client
from .effects import Create, Edit, Outcome, Target
from .publication_readback import Draft, observe, validate_target
from .publication_retry import Retry
from .publication_scope import ROOT, Run, digest, freeze, open_run, read_private, select_unit
from .recovery import require
from .session import INVALID


@dataclass(frozen=True)
class Slot:
    run: Run
    target: Target
    layer: str | None
    number: int | None
    original: str

    @property
    def kind(self) -> str:
        return "edit" if self.number else "create"

    def reply(self, action: str, snapshot: Snapshot, **fields) -> dict:
        return dict(action=action, owner=asdict(self.run.owner), original=self.original,
                    version=snapshot.version, **fields)

    def intent_for(self, draft: Draft) -> Intent:
        return Intent(self.original, self.target.repository, f"{self.kind}-{digest(asdict(draft))}")

    def verify(self, *, request: dict, snapshot: Snapshot) -> None:
        require(request["owner"] == asdict(self.run.owner), "owner_mismatch")
        require(request["original"] == self.original, "publication_mismatch")
        version = request["expected_version"]
        require(type(version) is int and version == snapshot.version, "stale_version")


def _slot(run: Run, request: dict) -> Slot:
    target = validate_target(request["target"])
    layer = request.get("layer")
    unit = select_unit(run=run, target=target, layer=layer)
    kind = request["kind"]
    number = request.get("number")
    if kind == "edit":
        require(type(number) is int and number > 0, "pull_request_number_required")
    else:
        require(kind == "create" and "number" not in request, "invalid_change")
    key = digest([run.binding, unit, kind, number])
    return Slot(run, target, layer, number, "publication-" + key)


def _inputs(*, slot: Slot, request: dict) -> dict:
    companion = "previous_body_file" if slot.number else "title_file"
    allowed = {"action", "client", "kind", "target", "layer", "number", "body_file", companion}
    if request["action"] == "begin":
        allowed.update(("owner", "original", "expected_version"))
    require(request.keys() <= allowed, "unexpected_publication_fields")
    return {name: read_private(Path(request[name])) for name in ("body_file", companion)}


def _draft(slot: Slot, files: dict) -> Draft:
    body = files["body_file"]
    require(bool(body.strip()), "empty_body")
    if slot.number:
        previous = files["previous_body_file"]
        require(previous != body, "unchanged_body")
        return Draft(Edit(slot.target, body, slot.number, previous), None)
    title = files["title_file"]
    require(bool(title.strip()) and title.isprintable(), "invalid_title")
    return Draft(Create(slot.target, body), title)


def _freeze(*, slot: Slot, request: dict) -> Intent:
    contents = _inputs(slot=slot, request=request)
    intent = slot.intent_for(_draft(slot, contents))
    for name, content in contents.items():
        freeze(f"{slot.original}.{name}", content)
    return intent


def _frozen(slot: Slot, intent: Intent) -> tuple[Draft, dict]:
    names = ["body_file", "previous_body_file" if slot.number else "title_file"]
    files = {name: ROOT / f"{slot.original}.{name}" for name in names}
    draft = _draft(slot, {name: read_private(path) for name, path in files.items()})
    require(slot.intent_for(draft) == intent, "check_the_saved_target_and_draft")
    return draft, {name: str(path) for name, path in files.items()}


def _existing(slot: Slot, snapshot: Snapshot) -> Intent | None:
    intents = snapshot.pending | {item.intent for item in snapshot.outcomes}
    entries = [intent for intent in intents if intent.original == slot.original]
    require(len(entries) < 2, "ambiguous_publication")
    return entries[0] if entries else None


def _inspect(slot: Slot, snapshot: Snapshot, intent: Intent | None) -> dict:
    if intent is None:
        require(slot.run.binding["mode"] == "initialize", "review_legacy_history")
        return slot.reply("fresh", snapshot)
    _frozen(slot, intent)
    if intent in snapshot.pending:
        return slot.reply("pending", snapshot, reason="reconcile_before_repeating")
    outcome = next(item for item in snapshot.outcomes if item.intent == intent)
    require(outcome.evidence.parent == ROOT, "receipt_mismatch")
    receipt = json.loads(read_private(outcome.evidence))
    require(receipt["operation"] == intent.operation, "receipt_mismatch")
    return slot.reply("adopt", snapshot, number=receipt["number"])


def _adopt(*, slot: Slot, intent: Intent, snapshot: Snapshot, number: int) -> dict:
    receipt = dict(operation=intent.operation, number=number)
    evidence = freeze(secrets.token_hex(24) + ".receipt", json.dumps(receipt))
    require(is_active(), "approval_changed")
    proven = slot.run.store.confirm(intent=intent, expected_version=snapshot.version,
                                    step=slot.original, evidence=evidence)
    slot.run.publish(proven)
    return slot.reply("adopt", proven, number=number)


def _deliver(*, slot: Slot, intent: Intent, snapshot: Snapshot, action: str) -> dict:
    _, files = _frozen(slot, intent)
    if slot.number:
        files["number"] = slot.number
    require(slot.run.store.read() == snapshot and is_active(), "checkpoint_or_approval_changed")
    return slot.reply(action, snapshot, **files)


def _record(*, slot: Slot, snapshot: Snapshot, request: dict) -> dict:
    intent = _freeze(slot=slot, request=request)
    draft, _ = _frozen(slot, intent)
    evidence = observe(draft)
    require(evidence.outcome in (Outcome.MATCH, Outcome.ABSENT), "verify_the_original_pull_request")
    require(is_active(), "approval_changed")
    begun = slot.run.store.begin(intent=intent, expected_version=snapshot.version)
    slot.run.publish(begun)
    if evidence.outcome == Outcome.MATCH:
        return _adopt(slot=slot, intent=intent, snapshot=begun, number=evidence.number)
    return _deliver(slot=slot, intent=intent, snapshot=begun, action="begun")


def _reconcile(*, slot: Slot, snapshot: Snapshot, intent: Intent) -> dict:
    require(intent in snapshot.pending, "inspect_saved_result")
    draft, _ = _frozen(slot, intent)
    evidence = observe(draft)
    if evidence.outcome == Outcome.MATCH:
        return _adopt(slot=slot, intent=intent, snapshot=snapshot, number=evidence.number)
    require(evidence.outcome == Outcome.ABSENT, "verify_the_original_pull_request")
    retry = Retry(run=slot.run, intent=intent, draft=draft, snapshot=snapshot, layer=slot.layer)
    charged = retry.reserve(evidence)
    return _deliver(slot=slot, intent=intent, snapshot=charged, action=slot.kind)


def _process(run: Run, request: dict) -> dict:
    snapshot = run.read()
    action = request["action"]
    if action == "initialize":
        return dict(action="initialized", owner=asdict(run.owner), version=snapshot.version)
    slot = _slot(run, request)
    intent = _existing(slot, snapshot)
    if action == "inspect":
        return _inspect(slot, snapshot, intent)
    if action != "legacy":
        slot.verify(request=request, snapshot=snapshot)
    if action in ("begin", "legacy"):
        require(intent is None, "inspect_existing_publication")
        return _record(slot=slot, snapshot=snapshot, request=request)
    require(intent is not None, "intent_missing")
    return _reconcile(slot=slot, snapshot=snapshot, intent=intent)


def _validate_request(request: dict) -> None:
    action = request["action"]
    require(action in ("initialize", "inspect", "legacy", "begin", "reconcile"), "unknown_action")
    if action == "initialize":
        require(set(request) == {"client", "action"}, "unexpected_setup_fields")
    if action in ("inspect", "reconcile"):
        allowed = {"action", "client", "kind", "number", "target", "layer"}
        if action == "reconcile":
            allowed.update(("owner", "original", "expected_version"))
        require(request.keys() <= allowed, "unexpected_fields")


def reconcile(*, path: Path, request: dict) -> dict:
    try:
        _validate_request(request)
        run = open_run(path=path, client=Client(request["client"]), action=request["action"])
        return _process(run, request)
    except CheckpointError as error:
        return dict(action=Action.HOLD, reason=f"{error}. Verify the saved publication before proceeding.")
    except INVALID + (IndexError, OverflowError, subprocess.SubprocessError):
        return dict(action=Action.HOLD, reason="Verify the workflow, private files and GitHub readback before proceeding.")
