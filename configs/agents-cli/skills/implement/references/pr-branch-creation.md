# Name the PR branch and verify its base

Use [branch selection](pr-awareness.md#branch-selection) to decide when to derive a new branch. The coordinator owns this decision. A worker must never switch the caller’s checkout.

## Resolve the destination

Run [get-pr-branch-name.py](../scripts/get-pr-branch-name.py) with the PR label from the verified feature checkout. Confirm the result before recording the destination.

The helper strips a final `-t<digits>` and then `-pr<digits>` or `/pr<digits>`. It appends `-pr<N>` to the feature name. The hyphen lets the original feature branch coexist with later branches in Git.

Resume only a recorded assignment after reconciling its owner and checkout. An existing name alone cannot establish ownership. Hold a collision and report both the branch and the path.

## Verify every parent

Check the selected tasks and external prerequisites first. Task links constrain readiness. Only PR links under Dependencies or legacy Depends on supply parents. Recheck the recorded draft bases, live branch tips and verified results before using them.

For each merged or squashed parent, verify its landed changes on the refreshed root. Record the result and revision as a prerequisite.

Before [initialization](supervision.md#supervise-a-run), validate a private delivery plan. Keep direct code parents in plan order unless their changes verifiably landed. Retain unpublished parents, other prerequisites and the original source plan.

Use that copy for scheduling and publication. Recheck before dispatch, integration, publication and on resume. If the ordered parents change, hold the unit and descendants. Never rewrite an enrolled list or initialize twice.

Reconcile any pending [draft](draft-reconciliation.md) before replacing a stale plan. A matching draft needs confirmation only. Hold unknown outcomes. For a verified unsent draft, follow [halt and restart](failure-and-halt.md#55---hold-affected-work) after clearance.

In the fresh run, carry forward costs, history and evidence. Rebuild the private copy against the refreshed root. Revalidate dependencies and repeat invalidated checks and approvals before requesting a new reservation.

Prepare the isolated checkout on the verified base through [layer branches](stacked-by-task.md#layer-branches) when `stack.wanted` is true or [the scheduler](scheduling.md) otherwise.

- With no open parents, use the confirmed root tip. The current checkout may already contain unrelated changes.
- With one open parent, start at its verified tip. Target its branch in the draft.
- With several open parents, use merge mode. Start at the first in plan order and include each additional verified tip only in the child.
  - Keep the first parent as the draft base. Identify the other dependencies in the PR description.

After incorporating every open parent, run the [dependency guard](../scripts/check-pr-dependencies-ready.py) for each new child. Pass the validated temporary plan path, PR label and child checkout.

For a code-only dependency awaiting publication, use the [verified scratch copy](failure-and-halt.md#pending-publication) for local ancestry checks. Keep required remote checks pending.

On a conflict, guard failure or uncertain result, preserve the branch, checkout and reservations. Report the path, refs and diagnostic. Reconcile before retrying. Only [batch-end branch recording](batch-end-pr-branch-record.md) writes the plan’s branch field.
