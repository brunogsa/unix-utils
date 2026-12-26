# Failure, stuck & halt - detail for /implement's §5.2, §5.3 and §5.5

Load this when acceptance fails (§5.1), on a §4 timeout, a self-reported `blocked` (§4.4), or any route to a halt. An accepted `done` skips this file (§5.4).

## §5.2 - On failure or a block: record the attempt, obey the verdict

### The full verdict set - for orientation

Handle `retry`, `stuck` and `halt-budget` here. The other five verdicts require a `pass` (§5.4).

| Verdict | When | Routes to |
|---|---|---|
| `retry` | a `fail`/`timeout` attempt, within the attempt limit and below the threshold for consecutive identical failures | re-dispatch the same task (§4) |
| `stuck` | a `blocked` attempt (first try), or `fail`/`timeout` attempts that exceed the limit or reach the threshold for consecutive identical failures | §5.3 below |
| `next-chunk` | a `pass` attempt on a task still `in_progress` - more of its chunks remain | §4 - dispatch that task's next chunk |
| `next-task` | a `pass` attempt, with another non-terminal task still pending | §3.4 - activate that task |
| `wait` | a `pass` attempt, no pending task eligible yet, another task still `in_progress` | §5.4 - dispatch nothing until its report lands |
| `gates` | a `pass` attempt, every task now `done`, none `blocked` | [the implementation workflow](../SKILL.md), §8.1 |
| `halted` | a `pass` attempt, either every task terminal with at least one `blocked`, or pending tasks remain with none `depends_on`-eligible | §5.5 below |
| `halt-budget` | non-pass dispatches (`attempts` not `pass`, + `gate_dispatches`) hit the batch cap, checked before anything else | §5.5 below |

### Record the attempt

Record one attempt for each outcome. Only `result` and `signature` differ.

- **A reported commit that doesn't resolve, or a `done` reporting none** (§5.1) → `result: "fail"`, `signature` the literal string `no-commits`.

  - The subagent reported success without verifiable commits and supplied no failure text.

- **Harness review** → `result: "fail"`. Use the unresolved finding as the signature or `missing-harness-review` for an absent or incomplete verdict.
  - Retry a missing review on the same task diff. For findings, pass the full set to the coder and recheck fixes before acceptance.
- **Timeout** → `result: "timeout"`, `signature` the literal string `timeout` - the subagent never reported back.
- **Self-reported block** → `result: "blocked"`, `signature` the subagent's own blocker statement verbatim, so the batch-end package can quote what needs clearing.

### Obey the verdict

Run `~/.claude/skills/implement/scripts/implement-loop-state.py <state-file>` and follow its verdict. Only this script sets the retry count.

- **`retry`** → After a timeout, require [swarm](../../swarm/SKILL.md) to confirm the worker, descendants and subprocesses stopped before reassigning their work. Preserve edits and hold overlapping work while any stop remains uncertain.

  - For a prepared task that needs edits, [request a revision](scheduling.md#dispatch-and-integrate) before reassigning it. A missing review alone needs no new worker.
  - Repeat §4’s assignment checks. Retry only the missing review or give the **same task** and the recorded failure to a fresh subagent.

- **`stuck`** → go to §5.3. Only non-pass attempts count toward either retry limit.
  - A `blocked` attempt returns `stuck` immediately. Only the human can clear it.

- **`halt-budget`** → the batch's dispatch budget is exhausted. Go to §5.5 below.
  - The same limit applies after a pass in §5.4.
  - Skip §8 because the batch is unfinished.

Load `debug-standards` before retrying a repeatedly failing task. Refer a `blocked` attempt directly to the human.

## §5.3 - On `stuck`: mark terminal, chain-abort dependents, advance

Set `status: "blocked"`. Use `reason: "blocked"` for a self-reported block and `reason: "stuck"` for repeated failures.

The script skips blocked tasks based on `status`. The batch-end report uses `reason` to distinguish stuck tasks from self-reported blocks.

Use `tasklist_update` to mark the task `completed`. The tool has no `blocked` state, so the state file's `reason` records the distinction.

**Chain-abort dependents before choosing the next task.** Follow `depends_on` transitively in the state file (§2.3). The script uses that same field.

Set `status: "blocked"`, `reason: "blocked-upstream"` and tasklist status `completed` for every dependent.
Mark the terminal task and all chain-aborted dependents `[Blocked]` in the plan (§6).

For `stack.wanted: true`, go straight to §5.5. The next layer requires the failed layer's accepted tip.

**Select the next task explicitly.** Only a `pass` can produce `next-task` (§5.4).
Run `implement-loop-state.py --next-eligible <state-file>` to apply §5.4's `next-task` dependency rules without a `pass`.

If the result contains a `task` ID, repeat §3.4 for that task.

For `task: "none"`, read `reason`. Either the terminal task lacks `[Done]` and blocks all remaining work, or the dispatch budget ran out.
**Skip the gates** and go to §5.5.

## §5.5 - Hold affected work

Hold the affected PR and its descendants when an attempt reaches `stuck`, a unit reaches `halted` or `halt-budget`, or a required gate fails. Apply the same scope to a rejected push or failed draft. Stop all dispatch on explicit pause, shared risk or uncertain scope.

Ask [swarm](../../swarm/SKILL.md) to account for every affected worker and nested process. Preserve edits, branches, checkouts and reservations. Keep unfinished reminders pending. Never run batch end on incomplete work.

If access alone prevents publication, record the pending action, base, head, checks and remote observations. Continue authorized local verification. Never infer that a push succeeded or use an unverified parent to release a child.

Before retrying, reconcile [per-task layers](stacked-by-task.md#layer-branches) when `stack.wanted` is true or [scheduled PRs](scheduling.md) for other label runs.

Keep each affected unit’s state and set its phase to `halted` when the unit must stop. Record the cause, pending action and any required human decision in session notes. Leave unaffected units active. Recheck eligibility across the selected PRs after each event.

When no authorized work can continue, report outstanding holds and verified drafts. Follow the [watch settings](watch-after-push.md) for PRs already opened. Preserve checkpoints for a fresh invocation. Recheck ownership, approvals, bases and outcomes before using any earlier result.
