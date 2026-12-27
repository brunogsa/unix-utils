# Failure, stuck & halt - detail for /implement's §5.2, §5.3 and §5.5

Load this when acceptance fails (§5.1), on a §4 timeout, a self-reported `blocked` (§4.4), or any route to a halt. An accepted `done` skips this file (§5.4).

## §5.2 - On failure or a block: record the attempt, obey the verdict

### The full verdict set - for orientation

`implement-loop-state.py` emits eight verdicts.

Handle `retry`, `stuck` and `halt-budget` here for failed or blocked attempts. The other five verdicts follow only a `pass` (§5.4).

| Verdict | When | Routes to |
|---|---|---|
| `retry` | the task has retries left or the reviewer verified [progress](#record-the-attempt), and no stop applies | re-dispatch the same task (§4) |
| `stuck` | a human blocker, repeated failure or exhausted task retries without verified progress | §5.3 below |
| `next-chunk` | a `pass` attempt on a task still `in_progress` - more of its chunks remain | §4 - dispatch that task's next chunk |
| `next-task` | a `pass` attempt, with another non-terminal task still pending | §3.4 - activate that task |
| `wait` | a `pass` attempt, no pending task eligible yet, another task still `in_progress` | §5.4 - dispatch nothing until its report lands |
| `gates` | a `pass` attempt, every task now `done`, none `blocked` | [the implementation workflow](../SKILL.md), §8.1 |
| `halted` | a `pass` attempt, either every task terminal with at least one `blocked`, or pending tasks remain with none `depends_on`-eligible | §5.5 below |
| `halt-budget` | non-pass dispatches (`attempts` not `pass`, + `gate_dispatches`) hit the batch cap, checked before anything else | §5.5 below |

### Record the attempt

Record one attempt per outcome. Keep every failure in the batch count.

- **A reported commit that doesn't resolve, or a `done` reporting none** (§5.1) → `result: "fail"`, `signature` the literal string `no-commits`.

  - The subagent reported success without verifiable commits and supplied no failure text.

- **Harness review** → `result: "fail"`. Use the unresolved finding as the signature. For a missing or incomplete verdict, use `missing-harness-review`, omit `review` and retry the same diff.

- **Timeout** → `result: "timeout"`, `signature` the literal string `timeout` - the subagent never reported back.
- **Self-reported block** → `result: "blocked"`, `signature` the subagent's own blocker statement verbatim, so the batch-end package can quote what needs clearing.

For each BLOCK, give the coder all findings. Give the next fresh reviewer the full diff and prior findings, including closed ones. Ask which previous defects they verified fixed and which remain or returned. Reuse each defect’s key even if the wording or location changes.

Copy the reviewer's evidence into the attempt's `review` object.

- `head` holds the full lowercase Git commit ID they reviewed.
- `open` lists stable keys for every current defect.
- `resolved` lists keys from the previous review they verified fixed. Start with `[]`.

Beyond the task limit, only a changed revision with every previous finding verified fixed and solely new findings can earn another retry. Missing evidence earns none. Repeated failures and the batch limit still stop retries. Only a fresh PASS accepts the task.

### Obey the verdict

Run `~/.claude/skills/implement/scripts/implement-loop-state.py <state-file>` and follow its verdict. Only this script sets the retry count.

- **`retry`** → retry the missing review directly or re-dispatch the **same task** as a fresh subagent (§4), passing the recorded failure as feedback.
- **`stuck`** → go to §5.3 below.
  - A `fail` or `timeout` becomes `stuck` when the script detects too many attempts or a repeated failure signature.

  - Both checks count only non-pass attempts. Passing chunks never consume the retry budget.

  - A `blocked` attempt returns `stuck` immediately. Only the human can clear the blocker, so a retry would waste a dispatch.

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

**Select the next task explicitly.** Only a `pass` can produce `next-task` (§5.4).
Run `implement-loop-state.py --next-eligible <state-file>` to apply §5.4's `next-task` dependency rules without a `pass`.

If the result contains a `task` ID, repeat §3.4 for that task.

For `task: "none"`, read `reason`. Either the terminal task lacks `[Done]` and blocks all remaining work, or the dispatch budget ran out.
**Skip the gates** and go to §5.5.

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

After clearing the blocker, delete this unit's state file (§2.3) and start a fresh `/implement`. Never resume the halted run.
