# Failure, stuck & halt - detail for /implement's §5.2, §5.3 and §5.5

Load before harness review or on failure, timeout, block or halt.

## §5.2 - Record the attempt and obey the verdict

### Save a task review

Both clients follow [shared dispatch](../../dispatch-and-verify-agents/SKILL.md) and [reviewer standards](../../reviewer-standards/SKILL.md). Keep judgment read-only.

1. Under lock, pin `review_assignment` from the request and `head` from the artifact independently of workers.

2. Start [`review_history`](../../../formats/review-history.md) with `assignment` and empty `rounds`.
   - Before dispatch, after results and on restart, run installed `review-state.py` with `--expected-assignment <assignment-file> --actual-revision <measured-head>`.

   Accept only after exit zero, decision review and head recheck.

3. Use the [review writer and reservation checks](../scripts/) from the harness root. Save JSON with `task` (ID), `previous` (exact history, initially `null`) and `review_history` (full proposal).

   ```sh
   python3 configs/agents-cli/skills/implement/scripts/implement-loop-state.py --save-review <state-file> <update-file>
   ```

   Save pending before discovery. Save results, decisions and immutable proof before acting. Each `review_id` and `index` pair counts once.

   After repairs, pin the revision and save the next pending round together before dispatch. Preserve identity, base and authority.

   Serialize other writes on `<state-file>.lock`. Stop, reload and reconcile failed or conflicting writes.

4. Preserve legacy `head`, `open` and `resolved` attempts, spending and outstanding IDs. Resolve ambiguities first.

   After migration, verify closures, validate history and obtain fresh approval before claiming dependents or entering gates.

### After approval

Reuse PASS only for unchanged work with current evidence. Changes invalidate approval. Only material edits after PASS permit successors. Never extend or overwrite completed reviews or bypass incomplete, failed, exhausted or held work.

Under `<unit-file>.lock` before dispatch, link the owning task to a separate persistent file outside `/tmp/implement_*`. Record its path, predecessor and successor review IDs, measured revision and edit reason. Preserve approvals, findings, evidence and spending.

Scope the file to this unit and assignment. Set `phase: "tasks"`, `attempts: []` and one `tasks` entry with the same `id`, `status: "in_progress"`, `depends_on: []` and actual `head`. Copy `review_assignment` changing only `review_id` and `revision` to match the link.

[Save and verify](#save-a-task-review) there. Resume the same pending successor with its evidence. Reconcile missing or inconsistent links, identity or evidence first. Hold affected work, dependents and publication until fresh `harness-reviewer` PASS on the full task diff.

The orchestrator enforces holds. Record required reruns on the original unit, which alone controls dispatch, budget and gates. Preserve tasks, counts, limits, phase, holds and permissions.

### Review decisions

Check the saved decision against the loop verdict. Missing evidence or authority blocks claims on the task and dependents. Continue independent work.

- Resume only unfinished `pending` work at the same index. Missing verdicts, disputed claims, incomplete confirmation, checks or specialist approval keep the task open.

- On `challenge`, complete missing or pending reassessments first. A `rejected` reassessment holds only its ID. Retry that ID only with the accepted revised diagnosis and approach.

- On `recovery`, follow [shared dispatch](../../dispatch-and-verify-agents/SKILL.md). Keep dependent work on hold until independent verification closes the defect.

  When the assigned worker has returned, confirm no one is still working on the task. If the owner, stop state or return is uncertain, wait.

  For an `in_progress` task, [save](#save-a-task-review) `worker_returned: true` with the task ID and identical `previous` and `review_history`. This returns the task to `pending` under lock. It grants no dispatch.

  Reload the task. Follow §3.1 to verify dependencies outside this unit before each claim and again before dispatch. Hold on missing evidence.

  Claim each action in a separate save. Dispatch only on a new receipt matching the `task`, original `id` and `action` (`investigate` or `repair`). A repeated save, missing receipt or mismatch grants nothing.

After reassessment or handoff, replay the task's saved decision without spending another round. Honor human stops and pending approvals.

On review `retry`, require `fail` with `can_review` and current evidence. Dispatch only independently confirmed blockers marked `repair` and authorized by §4. Batch them even when other IDs remain held. Hold retries without eligible repairs.

Run [focused checks](../../proof-review/SKILL.md) first. Send full diff, history, current results and [repair scope](../../reviewer-standards/SKILL.md). Require verified closures, passing checks, fresh full-task harness PASS and `pass` for §5.4.

Honor ordinary stops and review limits. On `stuck` use §5.3. Without independent or resumable work, report missing evidence and halt (§5.5).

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
| Review `retry`, `pending`, `challenge`, `recovery` | Follow [review decisions](#review-decisions). |
| `stuck` | Apply §5.3 for human blocks, repeated signatures, exhausted attempts or unresolved review stops. |
| `halt-budget` | Ordinary failures plus `gate_dispatches` reached the batch limit. Halt immediately (§5.5), even after a pass. |
| `reconcile-task`, `next-task`, `wait`, `gates`, `halted` | Follow [§5.4](../SKILL.md#54-on-an-accepted-done---advance) after a pass. |

Load `debug-standards` before retrying repeated failures. Reconciling a recorded pass consumes no retry.

Check `--budget` before dispatch. Honor holds in `--next-eligible` for single claims and `--eligible-set` for parallel claims. Empty results may indicate pending work. Eligibility grants no approval.

## §5.3 - On `stuck`: mark terminal, chain-abort dependents, advance

Set `status: "blocked"` with `reason: "blocked"` for self-reported blocks or `reason: "stuck"` for repeated failures.

The script skips blocked tasks. Use `completed` because `tasklist_update` lacks `blocked`. The batch report reads `reason`.

Before selection, follow `depends_on` transitively (§2.3). Give every dependent `status: "blocked"`, `reason: "blocked-upstream"` and tasklist status `completed`. Mark the terminal task and dependents `[Blocked]` in the plan (§6).

Only `pass` produces `next-task`. Run `implement-loop-state.py --next-eligible <state-file>` (§5.4). Repeat §3.4 for the selected `task`.

For `task: "none"`, check budget, reason and `in_progress`. Wait for live siblings or resume outstanding reviews when allowed. Otherwise halt (§5.5).

## Pending publication

If GitHub access alone blocks a push, draft or update, keep it pending. Preserve the phase. Log failure, branch, base and head commits, completed checks and next action in session notes. Never record unconfirmed pushes, present incomplete packages or mark delivery complete.

Run the leak check and both enabled gates locally. Pin the final checked commits. Prepare other eligible branches in order. Respect explicit delivery, merge and approval prerequisites. Failed gates, divergent branches and uncertain bases still require §5.5.

For branch selection and ancestry only, give `need-git-checkout.py`, branch lookup and the dependency guard a scratch plan copy. Add missing `Branch:` fields there only for finished local units with tips verified against checked commits. Preserve original push records. Never replace required remote checks with local tips.

On reconnection, reconcile remote refs and existing PRs before retrying in dependency order. Rerun affected checks on changed inputs. Verify each remote result before advancing delivery. If all work is blocked, apply §5.5 and preserve the queue for a fresh run.

## §5.5 - Halt: stop where you stand and wait for the human

Halt when any condition applies.

- A `halted` or `halt-budget` verdict (§5.2 above, or §5.4).
- §5.3 finds no runnable task and at least one terminal task lacks `[Done]`.
- [the implementation workflow](../SKILL.md), §8.3 repo-green gate exhausting its fix attempts with a batch-caused failure still red.
- A push or PR failure outside [pending publication](#pending-publication).

- Set `phase: "halted"` for every unfinished unit, including earlier units awaiting publication. The Stop hook checks the whole session.

- Record each blocked task's required human action in `<scratchpad>/notes.md`.

- Keep outstanding batch-end `[Reminder]` entries `pending`. Gates, push, package and PR require a finished batch.

- Leave remaining PR labels untouched. Forbid branch creation and task dispatch for them.
- Report only blocked tasks and required actions briefly. Then run only `watch-pr` for existing PRs per `watch-after-push.md`. The Stop hook releases on `phase: "halted"`.

After clearance, archive the state and start a fresh `/implement`. Carry forward spending, assignments, original evidence and unresolved reviews. Never restart the halted loop.
