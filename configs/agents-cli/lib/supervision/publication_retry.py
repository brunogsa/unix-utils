from dataclasses import dataclass, replace
import subprocess

from . import live
from .activation import is_active
from .checkpoint import CheckpointError, Intent, Need, Snapshot, Unresolved
from .decision import Action
from .effects import Outcome, assess
from .publication_readback import Draft, Observation, observe
from .publication_scope import Run, open_run, select_unit
from .recovery import Candidate, current_owners, operation_candidate, require, reserve_once
from .session import INVALID, Session


@dataclass(frozen=True)
class Retry:
    run: Run
    intent: Intent
    draft: Draft
    snapshot: Snapshot
    layer: str | None

    def pause(self, outcome: Unresolved) -> None:
        if any(item.intent == self.intent for item in self.snapshot.needs):
            return
        require(is_active(), "approval_changed")
        need = Need.READBACK if outcome == Unresolved.AMBIGUOUS else Need.USER_INPUT
        held = self.run.store.hold(intent=self.intent, expected_version=self.snapshot.version, outcome=outcome, need=need)
        self.run.publish(held)

    def readback(self) -> Observation:
        try:
            evidence = observe(self.draft)
        except INVALID + (IndexError, OverflowError, subprocess.SubprocessError):
            self.pause(Unresolved.AMBIGUOUS)
            raise
        if evidence.outcome not in (Outcome.MATCH, Outcome.ABSENT):
            self.pause(Unresolved.AMBIGUOUS)
            raise CheckpointError("verify_the_original_pull_request")
        return evidence

    @property
    def session(self) -> Session:
        session = self.run.session
        if session is None:
            raise CheckpointError("check_the_pending_publication_with_the_coordinator")
        return session

    def eligible(self, evidence: Observation) -> Candidate:
        session = self.session
        require(self.intent in self.snapshot.pending, "publication_not_pending")
        require(all(item.intent != self.intent for item in self.snapshot.needs), "manual_review_required")
        owners = current_owners(session.owner)
        require(live.workflow_path(session.owner) == self.run.path, "workflow_changed")
        require(owners.unit == self.run.binding["unit"], "unit_changed")
        candidate = operation_candidate(owners=owners, session=session, intent=self.intent, snapshot=self.snapshot)
        result = assess(intent=self.draft.change, readback=evidence.readback, decision=candidate.decision)
        require(result.can_retry, candidate.decision.reason)
        return candidate

    def recheck(self) -> Candidate:
        run = open_run(path=self.run.path, client=self.run.owner.client, action="inspect")
        charged = run.read()
        require(run.binding == self.run.binding and charged.version == self.snapshot.version + 1,
                "publication_changed")
        select_unit(run=run, target=self.draft.change.target, layer=self.layer)
        current = replace(self, run=run, snapshot=charged)
        return self.eligible(current.readback())

    def reserve(self, evidence: Observation) -> Snapshot:
        if (self.run.owner.run, self.intent.operation) in self.snapshot.spent_operations:
            self.pause(Unresolved.EXHAUSTED)
            raise CheckpointError("retry_exhausted")
        initial = self.eligible(evidence)
        decision = reserve_once(session=self.session, snapshot=self.snapshot, initial=initial, observe=self.recheck)
        require(decision.action == Action.RETRY, decision.reason)
        return self.run.store.read()
