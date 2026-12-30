# Failure, stuck & halt - detail for /implement's §5.2, §5.3 and §5.5

Load before harness review or on failure, timeout, block or halt.

## Supervise a run

For supervised recovery or missing ownership, follow [run supervision](supervision.md#supervise-a-run). Only installation operators may change approval.

## Installation handoff

Only for activation, upgrade or rollback, follow the [installation handoff](supervision.md#installation-handoff).

### Activate supervision

For activation follow [the operator procedure](supervision.md#activate-supervision).

### Revoke approval

For rollback follow [the revocation procedure](supervision.md#revoke-approval).

## §5.2 - Record the attempt and obey the verdict

### Save a task review

Before harness review, use [the review writer](task-review.md#save-a-task-review).

### After approval

On recheck or edits after PASS, [verify approval and handle successors](task-review.md#after-approval).

### Review decisions

For review verdicts, follow [the decision procedure](task-review.md#review-decisions).

### Record the attempt

Record each ordinary attempt separately with one outcome and signature.

- `fail` with `no-commits` for missing or unresolved commits.
- `timeout` with `timeout` for expired dispatches.
- `blocked` with the agent's exact blocker. Refer it directly to the human.

Each validated assessment spends one round. Exclude matched reviews from repeated signatures, task retries and batch charges. Retain unmatched charges and ordinary failures across restarts.

### Obey the verdict

After each attempt, run [implement-loop-state.py](../scripts/implement-loop-state.py) with `<state-file>`. Serialize parallel reports so it judges the latest attempt's task. Verify the target on replay.

| Verdict | Next step |
|---|---|
| Ordinary `retry` | Redispatch the same task with failure feedback (§4). |
| Review `retry`, `pending`, `challenge`, `recovery` | Follow [review decisions](task-review.md#review-decisions). |
| `stuck` | Apply §5.3 for human blocks, repeated signatures, exhausted attempts or unresolved review stops. |
| `halt-budget` | Ordinary failures plus `gate_dispatches` reached the batch limit. Halt immediately (§5.5), even after a pass. |
| `reconcile-task`, `next-task`, `wait`, `gates`, `halted` | Follow [§5.4](../SKILL.md#54-on-an-accepted-done---advance) after a pass. |

After a timeout, use [swarm](../../swarm/SKILL.md) to confirm the worker, descendants and subprocesses stopped. Preserve edits and hold overlapping work until every stop is confirmed. Repeat §4’s assignment checks before retrying.

For a scheduled task already prepared for integration, [request a revision](scheduling.md#dispatch-and-integrate) before reassigning edits. A missing review alone needs no new worker.

Load `debug-standards` before retrying repeated failures. Reconciling a recorded pass consumes no retry.

Check `--budget` before dispatch. Honor holds in `--next-eligible` for single claims and `--eligible-set` for parallel claims. Empty results may indicate pending work. Eligibility grants no approval.

## §5.3 - Hold a stuck task and its dependents

Set `status: "blocked"` with `reason: "blocked"` for self-reported blocks or `reason: "stuck"` for repeated failures.

The script skips blocked tasks. Use `completed` because `tasklist_update` lacks `blocked`. The batch report reads `reason`.

Before selection, follow `depends_on` transitively (§2.3). Give every dependent `status: "blocked"`, `reason: "blocked-upstream"` and tasklist status `completed`. Mark the terminal task and dependents `[Blocked]` in the plan (§6).

For a PR or a per-task stack, go directly to §5.5. Hold this PR and its descendants. Recheck only unaffected PRs in merge mode.

For a plain, unstacked task batch, run `implement-loop-state.py --next-eligible <state-file>` (§5.4). Only a pass produces `next-task`. Repeat §3.4 for the selected `task`.

For `task: "none"`, check budget, reason and `in_progress`. Wait for live siblings or resume outstanding reviews when allowed. Otherwise halt (§5.5).

## Pending publication

When GitHub access blocks delivery or before any PR dispatch, follow [local continuation and publication reservations](pending-publication.md#pending-publication), including on resume after a normal Stop.

## §5.5 - Hold affected work

Hold the affected PR and its descendants on `stuck`, `halted` or `halt-budget`, or when a required gate fails. Hold a plain task batch when §5.3 finds no runnable work. Stop all dispatch on explicit pause, shared risk or uncertain scope.

For a rejected push or failed draft, check [pending publication](#pending-publication) first. Hold affected work on other publication failures. Never infer a successful push or release a child on an unverified parent.

Ask [swarm](../../swarm/SKILL.md) to account for every affected worker and nested process. Preserve edits, branches, checkouts and reservations. Keep unfinished batch-end reminders pending. Never run batch end on incomplete work.

Set `phase: "halted"` for each unit that must stop. Record the cause, pending action and required human decision for each blocked task in `<scratchpad>/notes.md`. Leave unaffected units active. Recheck eligibility after each event.

When no authorized work can continue, report outstanding holds and verified drafts. Follow the [watch settings](watch-after-push.md) for PRs already opened.

After clearance, archive the halted state and start a fresh `/implement`. Carry forward spending, assignments, original evidence and unresolved reviews. Never restart a halted loop.

Before retrying, reconcile [per-task layers](stacked-by-task.md#layer-branches) for `stack.wanted` or [scheduled PRs](scheduling.md) for other label runs. Recheck ownership, approvals, bases and outcomes before reusing any result.

## Reconcile a recorded pass

- **`reconcile-task`**. A pass was recorded while the task still shows `in_progress`. Match the checkout, commits and evidence to every planned case. Check required approvals and supervision holds before marking it done.
  - Resume only the first unverified step. Hold uncertain work. Never repeat a verified step or count the pass again. Rerun the verdict after reconciliation.
