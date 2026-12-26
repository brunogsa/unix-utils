# Name the PR branch and verify its base

Use [branch selection](pr-awareness.md#branch-selection) to decide when to derive a new branch. The coordinator owns this decision. A worker must never switch the caller’s checkout.

## Resolve the destination

Run [get-pr-branch-name.py](../scripts/get-pr-branch-name.py) with the PR label from the verified feature checkout. Confirm the result before recording the destination.

The helper strips a final `-t<digits>` and then `-pr<digits>` or `/pr<digits>`. It appends `-pr<N>` to the feature name. The hyphen lets the original feature branch coexist with later branches in Git.

Resume only a recorded assignment after reconciling its owner and checkout. An existing name alone cannot establish ownership. Hold a collision and report both the branch and the path.

## Verify every parent

Check the selected tasks and external prerequisites first. Task links constrain readiness. Only PR links under Dependencies or legacy Depends on supply parents. Recheck the recorded draft bases, live branch tips and verified results before using them.

Prepare the isolated checkout on the verified base through [layer branches](stacked-by-task.md#layer-branches) when `stack.wanted` is true or [the scheduler](scheduling.md) otherwise.

- With no open parents, use the confirmed root tip. The current checkout may already contain unrelated changes.
- With one open parent, start at its verified tip. Target its branch in the draft.
- With several open parents, use merge mode. Start at the first in plan order and include each additional verified tip only in the child.
  - Keep the first parent as the draft base. Identify the other dependencies in the PR description.

For each new child, check the prepared tip against the [dependency guard](../scripts/check-pr-dependencies-ready.py) after incorporating every parent. Pass the plan path, PR label and child checkout. For a merged or squashed parent, verify its landed changes on the refreshed root.

Record the result and revision as a prerequisite. Rebuild and validate the temporary delivery plan with only direct open code parents, preserving their order and all other dependencies. Keep the source plan intact.

On a conflict, guard failure or uncertain result, preserve the branch, checkout and reservations. Report the path, refs and diagnostic. Reconcile before retrying. Only [batch-end branch recording](batch-end-pr-branch-record.md) writes the plan’s branch field.
