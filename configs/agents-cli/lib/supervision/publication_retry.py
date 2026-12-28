from dataclasses import dataclass

from . import live
from .checkpoint import Intent, Snapshot
from .decision import Action
from .effects import assess
from .publication_readback import Draft, Observation, observe
from .publication_scope import Run, open_run, select_unit
from .recovery import Candidate, current_owners, operation_candidate, require, reserve_once


@dataclass(frozen=True)
class Retry:
    run: Run
    intent: Intent
    draft: Draft
    snapshot: Snapshot
    layer: str | None

    def eligible(self, evidence: Observation) -> Candidate:
        session = self.run.session
        require(session is not None, "check_the_pending_publication_with_the_coordinator")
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
        require(run.binding == self.run.binding and run.read().version == self.snapshot.version + 1,
                "publication_changed")
        select_unit(run=run, target=self.draft.change.target, layer=self.layer)
        return self.eligible(observe(self.draft))

    def reserve(self, evidence: Observation) -> Snapshot:
        initial = self.eligible(evidence)
        decision = reserve_once(session=self.run.session, snapshot=self.snapshot, initial=initial, observe=self.recheck)
        require(decision.action == Action.RETRY, decision.reason)
        return self.run.store.read()
