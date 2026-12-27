# Failure, stuck & halt - detail for /implement's §5.2, §5.3 and §5.5

Load this before harness review, on failure, timeout, block or halt.

## §5.2 - Record the attempt and obey the verdict

### Save a task review

In Claude Code and Codex, the orchestrator follows [shared dispatch](../../dispatch-and-verify-agents/SKILL.md) and [reviewer standards](../../reviewer-standards/SKILL.md). Keep judgment read-only.

1. Under lock, pin task `review_assignment` from the request and `head` from the actual artifact before saving. Trust neither field from workers.

2. Start `review_history` with `assignment` and empty `rounds`. Run the shared `review-state.py` verifier before dispatch, after each result and on restart. Save decisions and evidence.

   Pass the assignment file via `--expected-assignment` and measured head via `--actual-revision`. Require exit zero and inspect the decision. Recheck head before acceptance.

3. Write an update JSON with `task` (ID), `previous` (exact saved history or `null` initially) and `review_history` (complete proposed record). Run this for every save.

   ```sh
   python3 configs/agents-cli/skills/implement/scripts/implement-loop-state.py --save-review <state-file> <update-file>
   ```

   From the harness root save pending before discovery. Save each result and decision before acting. Keep immutable evidence. The writer tracks one attempt per round by `review_id` and `index`.

   After edits refresh the pinned revision and save the next pending round together before dispatch. Keep the assignment's original identity, base and authority.

   Serialize other writes on `<state-file>.lock`. On failed writes or conflicts stop, reload and reconcile. Count identical deliveries once.

4. Retain legacy `head`, `open` and `resolved` attempts. Preserve spending and outstanding IDs. Reconcile ambiguous history before proceeding. Require fresh approval after migration.

   A bare pass cannot clear legacy findings. Require verified resolutions and a validated history before claiming dependents or entering gates.

### Review decisions

Check the saved decision and loop verdict together. Hold claims on the affected task and its dependents while evidence or authority is missing. Keep independent work moving.

- Resume only unfinished `pending` work at the same index. Missing verdicts, disputed claims, incomplete confirmation, checks or specialist approval keep the task open.

- For `challenge` record reassessment and replay before retry. Require the accepted approach. On `recovery`, save the handoff and freeze that ID's repair and task approval across restarts.

- A review `retry` permits one batch of authorized, independently confirmed blockers only on `fail` with `can_review` and matching `repair` actions. Follow §4's edit permissions.

  Hold retries without a permitted repair, including stale or absent evidence.

  Supply repair evidence, all prior IDs and current checks for a new assessment. Require verified closures. Only `pass` with all required checks and fresh full-task harness PASS advances §5.4.

- Honor ordinary stops and exhausted review allowance. On `stuck` use §5.3. Without independent or resumable work, report missing evidence and halt (§5.5).

### Record the attempt

Keep ordinary attempts separate. Record one outcome and signature each.

- Use `fail` with `no-commits` for missing or unresolved commits.
- Use `timeout` with `timeout` for an expired dispatch.
- Use `blocked` with the agent's exact blocker. Refer it directly to the human.

Each validated assessment spends one round. Exclude matched reviews from repeated signatures, task retries and batch charges. Preserve unmatched charges and ordinary failures across restarts.

### Obey the verdict

Run [implement-loop-state.py](../scripts/implement-loop-state.py) with `<state-file>` after each attempt. It judges the latest attempt's task. Serialize parallel reports through this check. Verify the target on replay.

| Verdict | Next step |
|---|---|
| `retry` | Follow [review decisions](#review-decisions) for reviews. Otherwise dispatch the same task afresh with failure feedback (§4). |
| `pending`, `challenge`, `recovery` | Follow [review decisions](#review-decisions). |
| `stuck` | Apply §5.3 for human blocks, repeated signatures, exhausted attempts or unresolved review stops. |
| `halt-budget` | Ordinary failures plus `gate_dispatches` reached the batch limit. Halt immediately (§5.5), even after a pass. |
| `next-chunk`, `next-task`, `wait`, `gates`, `halted` | Follow [§5.4](../SKILL.md#54-on-an-accepted-done---advance) after a pass. |

Load `debug-standards` before retrying repeated failures. Passing chunks consume no retries.

Check `--budget` before dispatch. Honor holds in `--next-eligible` for single claims and `--eligible-set` for parallel claims. Empty results can mean pending work. Eligibility alone grants no approval.

## §5.3 - On `stuck`: mark terminal, chain-abort dependents, advance

Set `status: "blocked"`. Use `reason: "blocked"` for a self-reported block and `reason: "stuck"` for repeated failures.

The script skips blocked tasks based on `status`. The batch-end report uses `reason` to distinguish stuck tasks from self-reported blocks.

Use `tasklist_update` to mark the task `completed`. The tool has no `blocked` state, so the state file's `reason` records the distinction.

**Chain-abort dependents before choosing the next task.** Follow `depends_on` transitively in the state file (§2.3). The script uses that same field.

Set `status: "blocked"`, `reason: "blocked-upstream"` and tasklist status `completed` for every dependent.
Mark the terminal task and all chain-aborted dependents `[Blocked]` in the plan (§6).

**Select the next task explicitly.** Only a `pass` can produce `next-task` (§5.4).
Run `implement-loop-state.py --next-eligible <state-file>` to apply §5.4's `next-task` dependency rules without a `pass`.

If the result contains a `task` ID, repeat §3.4 for that task.

For `task: "none"`, check budget, reason and `in_progress`. Wait for live siblings or resume outstanding reviews when allowed. Otherwise halt (§5.5).

## Pending publication

If only access to GitHub blocks a push, draft or update, keep that action pending. Record the failure, branch, base and head commits, completed checks and next action in session notes. Keep the current phase. Never record an unconfirmed push, present an incomplete package or mark delivery complete.

Run the leak check and both enabled gates locally. Pin the final checked commits. Prepare other eligible branches in order. Respect explicit delivery, merge and approval prerequisites. Failed gates, divergent branches and uncertain bases still require §5.5.

For branch selection and ancestry checks only, use a scratch copy of the plan. Add missing `Branch:` fields there for finished local units after verifying their tips against the checked commits. Pass that copy to `need-git-checkout.py`, branch lookup and the dependency guard. Keep the original plan's push records untouched. Never substitute a local tip for a required remote check.

When access returns, reconcile remote refs and existing PRs before retrying in dependency order. Rerun affected checks if inputs changed. Verify each remote result before advancing its delivery state. If only blocked work remains, apply §5.5 and preserve the queue for a fresh run.

## §5.5 - Halt: stop where you stand and wait for the human

Use this halt procedure for all of the following cases.

- A `halted` or `halt-budget` verdict (§5.2 above, or §5.4).
- §5.3 finds no runnable task and at least one terminal task lacks `[Done]`.
- [the implementation workflow](../SKILL.md), §8.3 repo-green gate exhausting its fix attempts with a batch-caused failure still red.
- A push or PR failure outside [pending publication](#pending-publication).

Follow the same steps in every case.

- Set `phase: "halted"` for every unfinished unit, including earlier units awaiting publication. The Stop hook checks the whole session.

- Write into `<scratchpad>/notes.md`, per blocked task, **exactly what a human must do to clear it**.

- Leave this unit's remaining batch-end `[Reminder]` entries `pending` because those steps never ran.
- **Run nothing further** except the watch below. The quality-gate tail, repo-green gate, push, package and PR all require a finished batch.
  - After the halt message, start `watch-pr` for PRs already opened per `watch-after-push.md`.
  - A mid-batch quality gate would flag tests still due. A package would invite review of unfinished work.

- On a PR-label run, leave remaining PRs untouched. Create no branches and dispatch no tasks for them.
- Report only the blocked tasks and what each needs in one short message.

Then stop. The Stop hook releases on `phase: "halted"`.

After clearance, archive the state and start a fresh `/implement`. Carry forward spending, assignments, original evidence and unresolved reviews. Never restart the halted loop.
