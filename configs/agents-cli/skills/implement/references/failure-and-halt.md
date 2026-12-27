# Failure, stuck & halt - detail for /implement's §5.2, §5.3 and §5.5

Load this before harness review, on failure, timeout, block or halt.

## §5.2 - Record the attempt and obey the verdict

### Save a task review

In Claude Code and Codex, the orchestrator follows [shared dispatch](../../dispatch-and-verify-agents/SKILL.md) and [reviewer standards](../../reviewer-standards/SKILL.md). Keep judgment read-only.

1. Under lock, pin `review_assignment` from the request and `head` from the artifact independently of workers.

2. Initialize `review_history` with `assignment` and empty `rounds`. Run shared `review-state.py` before dispatch, after results and on restart.

   Supply `--expected-assignment <assignment-file> --actual-revision <measured-head>`. Require exit zero, inspect the decision and recheck head before acceptance.

3. Save JSON with `task` (ID), `previous` (exact history, initially `null`) and `review_history` (full proposal) from the harness root.

   ```sh
   python3 configs/agents-cli/skills/implement/scripts/implement-loop-state.py --save-review <state-file> <update-file>
   ```

   Save pending before discovery and each result, decision and immutable proof before acting. The writer counts each `review_id` and `index` pair once.

   After repairs pin the revision and save the next pending round together before dispatch. Preserve identity, base and authority.

   Serialize other writes on `<state-file>.lock`. Stop, reload and reconcile failed or conflicting writes.

4. Preserve legacy `head`, `open` and `resolved` attempts, spending and outstanding IDs. Resolve ambiguities before proceeding.

   Require verified closures, validated history and fresh approval after migration before claiming dependents or entering gates.

### After approval

Reuse PASS for unchanged work with current evidence. Never extend or overwrite completed reviews. Only a material edit after PASS permits a successor. Invalidate approval for changed work. Never bypass incomplete, failed, exhausted or held work.

Under `<unit-file>.lock` before dispatch, link the owning task to a distinct persistent file outside `/tmp/implement_*`. Record its path, predecessor and successor review IDs, measured revision and edit reason. Preserve all approvals, findings, evidence and spending.

Scope the file to this unit and assignment. Set `phase: "tasks"`, `attempts: []` and one `tasks` entry with the same `id`, `status: "in_progress"`, `depends_on: []` and actual `head`. Copy `review_assignment` changing only `review_id` and `revision` to match the link.

[Save and verify](#save-a-task-review) there. Resume the same pending successor with its evidence. Require fresh `harness-reviewer` PASS on the full task diff. Hold affected work, dependents and publication until revalidated. Reconcile missing or inconsistent links, identity or evidence before proceeding.

The orchestrator enforces these holds. Record required reruns on the original unit. Use only that unit for task dispatch, budget and gates. Preserve tasks, counts, limits, phase, holds and permissions.

### Review decisions

Check the saved decision and loop verdict together. Hold claims on the affected task and its dependents while evidence or authority is missing. Keep independent work moving.

- Resume only unfinished `pending` work at the same index. Missing verdicts, disputed claims, incomplete confirmation, checks or specialist approval keep the task open.

- On `challenge`, hold that ID until reassessment accepts a revised diagnosis and approach. Replay before retry and require the accepted approach.

- On `recovery`, hold repairs until you verify every required handoff is saved as `open`. Complete missing or pending handoffs only with the required evidence and authority.

  Replay the saved decision for the same task and round without spending another round. Respect human stops and pending approvals.

  Keep each recovery ID on hold across restarts. Block task approval and dependents while recovery stays open. If only held IDs remain, continue independent work.

- On review `retry`, require `fail` with `can_review`. Dispatch one batch of independently confirmed blockers that §4 authorizes and the decision marks `repair`.

  Include eligible repairs even when another ID in that task remains on hold.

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

The script skips blocked tasks. Mark them `completed` via `tasklist_update`, which lacks `blocked`. The batch report reads `reason`.

Before selection, follow `depends_on` transitively (§2.3).

Set `status: "blocked"`, `reason: "blocked-upstream"` and tasklist status `completed` for every dependent.
Mark the terminal task and all chain-aborted dependents `[Blocked]` in the plan (§6).

Run `implement-loop-state.py --next-eligible <state-file>` for §5.4's dependency rules since only `pass` produces `next-task`.

Repeat §3.4 when `task` identifies a task.

For `task: "none"`, check budget, reason and `in_progress`. Wait for live siblings or resume outstanding reviews when allowed. Otherwise halt (§5.5).

## Pending publication

If only access to GitHub blocks a push, draft or update, keep that action pending. Record the failure, branch, base and head commits, completed checks and next action in session notes. Keep the current phase. Never record an unconfirmed push, present an incomplete package or mark delivery complete.

Run the leak check and both enabled gates locally. Pin the final checked commits. Prepare other eligible branches in order. Respect explicit delivery, merge and approval prerequisites. Failed gates, divergent branches and uncertain bases still require §5.5.

For branch selection and ancestry checks only, use a scratch copy of the plan. Add missing `Branch:` fields there for finished local units after verifying their tips against the checked commits. Pass that copy to `need-git-checkout.py`, branch lookup and the dependency guard. Keep the original plan's push records untouched. Never substitute a local tip for a required remote check.

When access returns, reconcile remote refs and existing PRs before retrying in dependency order. Rerun affected checks if inputs changed. Verify each remote result before advancing its delivery state. If only blocked work remains, apply §5.5 and preserve the queue for a fresh run.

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
