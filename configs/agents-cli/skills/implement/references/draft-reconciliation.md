# Publish and reconcile

When a gate fix advances the final integrated commit, use the approved [`resume`](scheduling.md#approval-fields) with the previous integration tip as `base_tip`. Rerun the checks and review for the new commit before requesting a handoff.

For an authorized draft at [batch end](../SKILL.md), send [`publish`](../scripts/draft_publication.py) with the final candidate fields, fresh [approval fields](scheduling.md#approval-fields), destination `branch` and draft `base`. A new `handoff` records intent. Keep this PR `pending` in the request through confirmation.

The push at §8.1 needs separate permission. Only the coordinator may publish. A scheduler handoff never authorizes a send. Require the [publication reservation](failure-and-halt.md#pending-publication) and [checked draft procedure](batch-end-pr.md#publish-the-checked-draft) for every send.

Read back the live branch and draft. Refresh origin. For `confirm`, copy the handoff fields into the event and add the observed `draft` number and `verified: true`. On interruption, reconcile first. A matching draft needs confirmation only. Hold unknown or mismatched results.

For verified absence, use `draft: null`. If the branch already exists, verify its exact tip and supply `draft_absent: true` only after independently checking GitHub. Request one new handoff before retrying. Never repeat a verified push.

Use `status` to inspect the checkpoint. Verify assignments, bases, workers, refs and reservations before reusing results. Never repeat parent merges or confirmed publication.

To resume integration for an unpublished PR while the run is unpaused, send `resume` with `pr`, `approved: true`, the recorded integration tip as `base_tip` and the verified current `tip`. Supply both tips even when they match.

Whenever you resume, report each confirmed draft in `prs`. Supply `status: open`, its number in `draft`, `draft_base`, `tip`, `verified: true`, owner and branch. Check the retained branch and remote even after removing its checkout. If the named PR has a confirmed draft, include its confirmation fields in the event.
