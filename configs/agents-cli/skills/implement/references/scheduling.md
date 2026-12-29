# Coordinate selected PRs

For PR labels with `stack.wanted: false`, the coordinator runs [schedule-ready-work.py](../scripts/schedule-ready-work.py) from the primary repository root. [Per-task layers](stacked-by-task.md) have separate destinations.

Set `snapshot` to a trusted JSON file outside disposable checkouts. Refresh it before each event.

```sh
scheduler=~/unix-utils/configs/agents-cli/skills/implement/scripts/schedule-ready-work.py
python3 "$scheduler" coordinate < "$snapshot"
```

Exit 1 means invalid input. On exit 0, read the JSON decision. For `status: held`, report `reason` and reconcile before retrying. Even on `ok`, inspect individual `held` tasks. Never use `tick` to bypass selection or checkpoints.

## Build the snapshot

This example assumes one authorized root task. Substitute the validated plan path, unique run ID, verified root branch and full commit, owner, destination, actual paths and client budget.

```json
{
  "plan": "/work/plan_payments.md",
  "run": "payments",
  "mode": "merge",
  "clients": 1,
  "authorized": true,
  "base": "main",
  "tip": "8a622724cd42daec155152efce91209f4a78ad37",
  "prs": {
    "PR-1": {
      "owner": "owner-1",
      "branch": "feature-1",
      "status": "pending"
    }
  },
  "eligible": {
    "PR-1": [
      1
    ]
  },
  "tasks": {
    "1": {
      "writes": [
        "feature-1.py"
      ],
      "callers": [],
      "outputs": [],
      "helpers": 1
    }
  },
  "estimates": {
    "1": {"cpu": 2, "memory_mib": 2048}
  },
  "gates": {},
  "active": [],
  "event": {
    "action": "dispatch"
  }
}
```

Only the coordinator sets authorization, approval and verification fields. Keep evidence for each action. A worker report grants no permission.

| Field | What to verify |
| --- | --- |
| `plan`, `mode` | Refresh the [validated plan](../../read-plan-tasks/SKILL.md). Preserve [stack mode](pr-awareness.md) on resume. Set `force_merge` only for an approved override. |
| `authorized`, `eligible` | For new starts, intersect authorized tasks with [loop state](../scripts/implement-loop-state.py) `--eligible-set <state-file>` per PR. Convert IDs to integers. Omit exhausted units and empty lists. If none remain, use `status` and wait. For revisions, recovery and publication, revalidate and include all previously authorized task IDs in the affected PR, including completed ones. |
| `base`, `tip`, `prs` | Refresh origin and compare local and live remote tips. Verify [every parent](pr-branch-creation.md) against the [delivery plan](../scripts/delivery_plan.py), completed tasks and batch gates. For `open` parents supply `tip`, `draft_base` and `verified: true`. For `merged` parents verify their `tip` is in the root before setting `verified`. |
| `tasks`, `gates` | Supply repository-relative paths in `writes`, `callers` and `outputs`. Require at least one write. Count peak extra checkouts in `helpers`. List every external approval in that task’s `requires`. For each name, verify the matching gate before setting `approved: true`, `verified: true` and `revision` equal to the root tip. |
| `clients`, `active` | Reserve capacity for unrelated and nested launches first. Set `clients` to the remaining total, including this run’s workers. For `dispatch` or `revise`, list only workers absent from stored checkpoints in `active`. Include the saved scope of every active worker in `tasks`. Stop if a declaration differs or is missing. |

## Dispatch and integrate

Replace `event.action` and put its arguments alongside it. Keep the same `run`. Use `status` to compare [each `prs` checkpoint](../scripts/delivery_checkpoint.py) with the [unit state](pr-awareness.md) before replaying an interrupted event.

1. Send `dispatch` at each [readiness check](../SKILL.md#schedule-the-selected-units). For a new PR, [reserve its checkout, first task and peak helpers together](../scripts/assignment_checkout.py). If the group cannot fit, queue it without creating a branch.
   - After a [capacity hold](../scripts/machine_headroom.py), repeat fresh dispatch checks with bounded delays and attempts, even without a completion. Verify each new `integration` base and record its pre-edit tip.

2. For each new `started` receipt, verify ownership and checkout. Record branch, path, slots and `in_progress` before launch. Have [swarm](../../swarm/SKILL.md) track each [dispatch](../../dispatch-and-verify-agent/SKILL.md).

3. After swarm confirms writers stopped, send `finish` with `pr`, numeric `task`, the worker’s `attempt` and verified `tip`. It moves the task from `active` to `pending`.

   - Every replacement gets a new `attempt`, even in the same checkout. Forward the value issued to that worker. Never attach the current attempt to an older report.

4. In PR task order, send `prepare` with `pr` and `task` to rebase onto the integration tip.
   - Before rebase and fast-forward the [inventory check](../../../lib/checkout/checkout_inventory.py) verifies tracked bytes and detects local files in incoming paths.
   - On a hold or conflict preserve the checkout. Run final checks and fresh independent review on `candidate.tip`.
   - If the checks or review require fixes, follow [the retry rules](failure-and-halt.md). For an authorized retry send `revise` with the current candidate’s `pr`, `task`, `base_tip` and `tip`.

     Only a new `started` receipt releases the same checkout for edits. Repeat steps 2 through 4.

5. For [`integrate`](../scripts/task_integration.py), copy all candidate fields into the event, including `base_tip`. Add the [approval fields](#approval-fields) below. Verify the fast-forward and `completed` entry before recording acceptance once.

### Approval fields

Set `approved: true` only with explicit approval for that action. Set `checks` to the full passing tip. Supply `review` with `verdict: PASS`, the same `tip` and the actual independent `reviewer`. Never combine PRs.

If either tip moves, discard acceptance. Repeat preparation, checks and fresh review after reconciling the change.

- For an approved integration advance, send `resume` with `pr`, old `base_tip`, verified new `tip` and `approved: true`.

- If a rebase finished before the checkpoint was saved or a prepared task branch moved, confirm the worker stopped.

  Compare the old and new commits and their changes against the integration base.

  Hold unexplained differences or unfinished Git operations.

  After verification and approval, send `reconcile_task` with `pr`, `task`, recorded worker `previous_tip`, current integration `base_tip`, observed private `tip`, `approved: true` and `verified: true`. This updates the pending worker’s tip without accepting its work.

## Publish and reconcile

When a gate fix advances the final integrated commit, use the approved `resume` above with the previous integration tip as `base_tip`. Rerun the checks and review for the new commit before requesting a handoff.

For an authorized draft at [batch end](../SKILL.md), send [`publish`](../scripts/draft_publication.py) with the final candidate fields, fresh [approval fields](#approval-fields), destination `branch` and draft `base`. A new `handoff` records intent. Keep this PR `pending` in the request through confirmation.

The push at §8.1 needs separate permission. Only the coordinator authorizes PR creation. Without a new handoff, do not repeat publication.

Read back the live branch and draft. Refresh origin. For `confirm`, copy the handoff fields into the event and add the observed `draft` number and `verified: true`. On interruption, reconcile first. A matching draft needs confirmation only. Hold unknown or mismatched results.

For verified absence, use `draft: null`. If the branch already exists, verify its exact tip and supply `draft_absent: true` only after independently checking GitHub. Request one new handoff before retrying. Never repeat a verified push.

Use `status` to inspect the checkpoint. Verify assignments, bases, workers, refs and reservations before reusing results. Never repeat parent merges or confirmed publication.

To resume integration for an unpublished PR while the run is unpaused, send `resume` with `pr`, `approved: true`, the recorded integration tip as `base_tip` and the verified current `tip`. Supply both tips even when they match.

Whenever you resume, report each confirmed draft in `prs`. Supply `status: open`, its number in `draft`, `draft_base`, `tip`, `verified: true`, owner and branch. Check the retained branch and remote even after removing its checkout. If the named PR has a confirmed draft, include its confirmation fields in the event.

## Handle failures and release checkouts

Send `fail` with `pr`, `task`, `attempt` and `scope`. Confirm the failed worker has stopped before reporting a local failure. Use `pause` immediately when you cannot confirm a stop.

A `local` failure holds that PR and descendants. Use `shared` or `unknown` to stop all launches. Send `pause` for an explicit pause. Follow [failure and halt](failure-and-halt.md).

Send [`account`](../scripts/worker_recovery.py) with `pr`, `task`, `attempt` and `stopped` for outstanding workers. Require swarm confirmation, including subprocesses, for `true`. Preserve uncertain work.

### Recover committed work during a hold

If a stopped worker committed before reporting its result, compare its changes with the last recorded tip. Verify the recorded attempt, checkout, assignment and integration base. Preserve uncommitted work. Hold unexplained differences.

Send `reconcile_stopped` with `pr`, `task`, `attempt`, saved `previous_tip`, observed `tip`, integration `base_tip`, `stopped: true`, `approved: true` and `verified: true` only after independent verification.

- Unfinished work must advance the stopped worker’s branch. After the hold clears, dispatch a fresh attempt in that checkout.
- For a pending task, verify that a rebase onto a newer integration tip finished before its checkpoint was saved. Apply the [same comparison](#approval-fields) as for `reconcile_task`.

  Hold other changes. Repeat preparation, checks and fresh review after resuming.

Neither case releases the hold or accepts the task.

### Recover an interrupted fast-forward

If Git advanced before the checkpoint was saved, pause the run. Confirm every writer stopped, including workers on other PRs. Compare the clean integration and worker checkouts with the approved candidate, branch, base and recorded attempt. Hold any unexplained difference.

While paused, send `reconcile_integration` with the original `integrate` fields, including [approval](#approval-fields), plus the worker’s `attempt` and `verified: true`.

This records the move without accepting the task or releasing the pause. If another worker committed before stopping, [reconcile its work](#recover-committed-work-during-a-hold) next. Use its PR’s current integration tip. Verify each stopped worker before resuming.

After resuming, repeat `prepare`, checks and independent review on the new base before `integrate`.

### Resume and clean up

If the first worker checkout failed, preserve the conflicting branch. Verify the untouched integration checkout, owner, base, parent tips and original task scope against the saved assignment. Keep that task eligible for resume. Resolve the collision before retrying dispatch.

After accounting and reconciliation, send `retry` with `pr` and the failed `task` for a local failure.

After a global stop, reverify all PRs and workers. Refresh every confirmed draft as `open`, even if its checkout still exists. Send an authorized [`resume`](#publish-and-reconcile) naming one `pr`. Run a fresh readiness check before relaunching.

Use [git-worktrees](../../git-worktrees/SKILL.md) to reconcile helper slots and clean up each inactive checkout after acceptance. Verify task containment or exact local and published PR tips first. Retain PR branches. Report retained paths, branches and reasons.

## Verify a requested worktree rehearsal

From the clean candidate root, run the [worktree scenarios](../scripts/tests/rehearse-worktrees.test.py) and both regression suites with the [repository runner](../../../../../run-tests.py). Use one pytest process to collect evidence for an independent observer. Keep the default worker budget for ordinary test runs.

```sh
tests=configs/agents-cli/skills/implement/scripts/tests
./run-tests.py "$tests/rehearse-worktrees.test.py" \
  "$tests/rehearsal_inventory.test.py" "$tests/rehearsal_capacity.test.py" \
  -- -o addopts= --import-mode=importlib -p no:cacheprovider
```

For an observed run, set `WORKTREE_REHEARSAL` to a JSON object before starting the runner. Supply the absolute path of the clean candidate as `checkout` and its full Git commit ID as `commit`. Choose a unique `run` using letters, digits, underscores or hyphens. Set `output` to a new absolute directory outside the candidate under a private parent.

Keep the runner log, exit status and each JSON file under `output`. Check each file's `run`, `checkout` and `commit` against the requested values before comparing its `observed` data. Finish independent checks after failures. Hold dependent writes and release if any required evidence fails or is missing.

The scenarios [isolate disposable repositories](../scripts/rehearsal_fixture.py), [record a worker run](../scripts/rehearsal_capture.py) and [simulate publication](../scripts/rehearsal_publication.py). They [run tasks serially and in parallel](../scripts/rehearsal_runs.py) and [compare the results](../scripts/rehearsal_comparison.py).

They also check [cleanup and recovery](../scripts/rehearsal_cleanup.py), [test collection and file isolation across checkouts](../scripts/rehearsal_inventory.py) and [worker capacity limits](../scripts/rehearsal_capacity.py).

To check two local JSON files, run [`python3 configs/agents-cli/skills/implement/scripts/check-worktree-rehearsal.py EXPECTED OBSERVED`](../scripts/check-worktree-rehearsal.py) from the repository root. It compares expectations pinned to a commit with observations of [worker execution](../scripts/rehearsal_worker.py), [skill discovery](../scripts/rehearsal_discovery.py) and [PR dependencies](../scripts/rehearsal_delivery.py). A match grants no authority to release or dispatch work.

## Run heavy commands

Run cheap checks first. Use the [task estimate](../../../formats/plan/references/plan-task-details-and-decisions.md#task-fields) for the next heavy command. In `estimates`, key each entry by task number and use positive whole numbers for CPU workers and memory in MiB. Estimate older tasks from similar work.

Add `"slot": "payments-db"` only for a check that needs exclusive access to that database. Use one [slot name](../scripts/heavy_capacity.py) across the repository’s worktrees. Unrelated checks can run together.

Keep estimates separate from `tasks` so a revised estimate leaves the assignment intact. Leave the memory floor free after accounting for other reservations. The scheduler checks [host and Linux container limits](../../../lib/machine/machine_capacity.py).

For scheduled unix-utils work, verify the assignment and [run the project tests](../../../../../run-tests.py) through `xdist` with an explicit worker count. The scheduler reserves slots before launch. The runner checks headroom and [pytest verifies and reuses the same slots](../../../../../conftest.py). Standalone runs and older snapshots without estimates let pytest claim its own slots. Set `UNIX_UTILS_AWAY=1` per command only when Bruno explicitly says he is away.

For `heavy`, keep the request’s `prs` with active PRs marked `pending`. Keep all task scopes. For each active ID in the `status` response, copy `prs[label].workers[str(id)]` into `active` once. Verify and refresh only its task tip. Include any other active workers.

The scheduler checks the saved attempt and pause state again before each launch, including retries. If a worker has stopped or been replaced, discard its queued commands.

[`heavy` uses the first helper slot](../scripts/heavy_worker.py). Serialize commands sharing that slot and verify vacancy between them. Use `cpu` for ordinary commands. Use `xdist` for the checkout’s test runner or direct parallel pytest with the scheduler’s interpreter.

```sh
python3 "$scheduler" heavy 1 xdist -- ./run-tests.py tests/example.test.py -- -n 2 < "$snapshot"
python3 "$scheduler" heavy 1 cpu -- make -j2 < "$snapshot"
python=$(python3 -c 'import sys; print(sys.executable)')
"$python" "$scheduler" heavy 1 xdist -- "$python" -m pytest -n 2 tests/test_feature.py < "$snapshot"
```

Check `status: finished` and the child's `exit`. Command output goes to stderr. On `held`, report the reason and queue only the unstarted command.

If the task outgrows its estimate, pause at the next safe checkpoint. Keep the worktree and edits, release idle resources and record the revised estimate in the tasklist. Refresh the snapshot and retry with the same assignment when capacity allows. Check the previous result before retrying any interrupted command.

For `heavy` only, optional `attempts` allows 1 to 20 tries. Use positive `retry_seconds` up to 60 and `timeout_seconds` up to 120 for the headroom probe. Recheck readiness when capacity changes.
