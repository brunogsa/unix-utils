---
name: implement
description: "Execute approved plans end-to-end using the session tasklist. Trigger: /implement [id(s)] or natural language (\"let's implement that\", \"implement this plan\") for a plan file or a plan approved in chat."
words-budget: 4096
---

## Usage

```
/implement <task-ids> | <PR-label(s)> [--auto] [--watch | --no-watch] [--watch-auto-solve | --no-watch-auto-solve]
```

Use [after-deploy resume](references/after-deploy-resume.md) when a delivery message says "merged" or "deployed" or `watch-pr` hands off a deployment.

The [watch flags](references/watch-after-push.md) set the watch options in §1.2.

During task execution, `--auto` uses supplied answers or defaults. If neither exists, it stops and names the missing decision.

`<task-ids>` selects plan headings by unique numeric prefix. Separate IDs with comma-space.

`<PR-label(s)>` selects tasks from the plan's PR Breakdown, e.g. `PR-1, PR-2`. Load [PR selection](references/pr-awareness.md) for these arguments.

For `validate-delivery-report <arguments>`, run `scripts/check-delivery-report.py` with the supplied arguments. Return the diagnostics and exit status. This standalone validation does not start plan execution.

Write `delivery-report_<slug>.md` in the working directory only after `/implement` finishes or the user explicitly requests a report. Report routine checks in chat.

## Execution model - orchestrator + per-task subagents

`/implement` runs asynchronously and hands the finished commits to the human for batch-end review.

- **Orchestrator**. This session checks setup, manages the tasklist, assigns tasks, verifies commits and reports at batch end. Only it starts subagents. It keeps only what it needs to coordinate them.

- **Task subagent**. Each task starts with fresh context. The subagent follows the procedure chosen in §4.0, verifies its work, commits and reports.
  - It reads the plan, the spec if available and `git log`. It ignores session history.

Run subagents on **Sonnet**. Their work is mechanical. Keep the orchestrator on a stronger model.

Under §5.4, dispatch tasks **in parallel** when their dependencies are satisfied and they share no files. Run other tasks sequentially.

### Two delivery shapes, chosen at §1.2 - never by the plan

A **unit** is one `PR-N` entry, or the `<task-ids>` run when the plan has no PR Breakdown.

**Not stacked** is the default. Each unit gets one PR with commits for its tasks.

**Stacked** delivery requires an explicit request. Each task gets a PR in the same stack. Run tasks sequentially and disable §5.4's parallel dispatch.

Both modes use the same plan. See [`references/stacked-by-task.md`](references/stacked-by-task.md) for the selection rules.

### A PR-label run is the same batch flow, repeated once per PR

`/implement PR-1, PR-2` resolves each label to its own task-id list, then runs **§3 through §8** once per PR, strictly in order.

Run §1 and §2 once for the entire batch.

Only for PR-label runs, load [`references/pr-awareness.md`](references/pr-awareness.md). It defines PR order, when to stop, label resolution, branch creation and recording, and each PR's gate, quality-gate and diff scope.

### Chain-abort, with no human gate

- **Blocked on human action**. Record any blocker only the human can resolve, such as missing access, an upstream API outage or an open decision. Never guess.
  - Continue until no independent tasks remain (§5.5).

- **Failed verification**. Re-dispatch the same task with the failure as feedback. The verdict script sets the attempt count (§5.2). Report the failure only if it persists.

## Skills to load

- `proof-standards`

## 1. Pre-flight (orchestrator)

Keep §1.2's worktree for the human. `run-tasks-in-worktrees` manages the worktrees it creates.

**Run §1 and §2 once** before execution. §3 starts each unit.

**Before each slow step in §1.4-§1.6, create a tasklist entry** for worktree creation, dependency installation or build, or baseline capture. Mark it `in_progress` at the start and `completed` at the end.

### 1.1. Locate the plan (and spec)

For a plan approved in chat, record the approved tasks with [tasklist](../tasklist/SKILL.md). Use [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md) to dispatch them in dependency order.

Keep the approved scope and verification, then report the results.

Otherwise, search only the current directory's top level.

```bash
ls -1 plan_*.md spec_*.md 2>/dev/null
```

Resolve candidates without prompting. Defer any ambiguity to §1.2's plan-pick question, which has no default.

- **One plan and one spec**. Use both and print the resolved paths.
- **Multiple plans or specs**. Number the matches in the plan-pick question. Pair each plan with the spec sharing its `<slug>`.
- **No plan**. Request the path in §1.2. If none is provided, **stop before execution** and name `to-plan` as the way to create a plan.
- **Plan without a spec**. Proceed with the plan alone. The spec is optional.

When a task starts, §3.4 assigns its PR issue to the user and sets it In Progress without asking. This is `implement`'s only tracker write.

`plan-to-issue-tracker` handles all other writes. `implement` does not check for differences between the plan and tracker.

### 1.2. Pre-flight defaults, stated - never asked

Before dispatch, state all chosen options in one chat block so the developer can correct assumptions without a pre-flight interview.

Use the listed defaults unless the developer already chose otherwise in the invocation or conversation. Copy any needed `.env` mid-run from the original checkout without asking.

- **Worktree**. Only on explicit request, create it from HEAD and symlink files into it (§1.4).
- **PR at batch end**. Open one after the gates by default. This setting affects only the PR.
  - Skip the PR when the repo's CLAUDE.md calls for direct commits to the default branch without a PR, as in a sole-maintainer repo.
  - Resolve the ticket ID per [create-pr](../create-pr/SKILL.md) without asking. If unresolved, omit it and say so in the block.

- **Stacked delivery**. Default to one PR per unit. See "Two delivery shapes" above.
  - Load [`references/stacked-by-task.md`](references/stacked-by-task.md) only on explicit developer request. It defines layer order and two gates that can override the request.

- **PR count over 4**. Warn in the block without asking or stopping, even under `--auto`.
  - Count the `PR-N` entries in scope, or the tasks in scope for stacked delivery.

  - Recommend running the first 4 PRs with `/implement PR-1, PR-2, PR-3, PR-4`, merging them, then planning the rest.

  - The run proceeds with every PR unless the developer narrows it.

  - Each PR past 4 adds a branch to sync whenever a lower PR changes. A 12-PR stack cost hours per sync round.

- **Quality-gate batch-end tail**. Run `/quality-gate` in §8.2 with auto-fix by default.
  - For auto-fix, pass `--auto`. A fresh judge marks findings Fix or Skip. Apply every Fix, review the commits once and report results.

  - Without auto-fix, pass `--report-only`. Apply only findings about missing planned tests. Leave the rest for the developer.

- **Repo-green gate at batch end**. Enable it by default for each PR only if the [local full-suite policy](../test-standards/SKILL.md) permits a local run. Decide independently of the quality gate.
  - When ineligible, run focused tests locally and use PR CI for the full suite when available.
  - When eligible, run both §1.6's baseline and §8.3's gate unless the developer opts out. The gate needs the baseline to classify pre-existing failures.

- **Watch CI after the last push**. Default to watching and auto-solving review threads, independently of the quality-gate's auto-fix setting.
  - When enabled, start `watch-pr` after the last push. See [`references/watch-after-push.md`](references/watch-after-push.md) for flags, exceptions and the interrupted-watch report.

- **Base ref**. Default to the output of `~/unix-utils/configs/agents-cli/scripts/resolve-base-ref.py`.

  For an explicit branch override, validate the literal with `git check-ref-format "refs/heads/<branch>"`.

  Check `refs/heads/<branch>` first. If it is missing, check `refs/remotes/origin/<branch>`.

  Stop if neither exists. Save the exact Git ref and the literal override in the state file for batch-end PR dispatch.

Use [interview-for-decisions](../interview-for-decisions/SKILL.md) to group decisions without defaults. The [client guide](../personal-environment/SKILL.md) identifies each client's question tool.

- **Plan pick**, only when §1.1 found multiple candidates.
- **Plan path**, only when §1.1 found no plan. Stop if the path is still missing (§1.1).

Under `--auto`, skip both questions. If a decision is missing, stop before dispatch with an error naming `plan pick` or `plan path`.

Record all choices for §2.3 to save in the state file.

### 1.3. Re-validate all three dependency checks - once, before any execution

Run all three checkers on the resolved plan before §2 creates any entries.

```bash
~/unix-utils/configs/agents-cli/scripts/read-plan-tasks.py validate <plan-file>
```

The first two checkers validate the dependencies in the Task Breakdown and PR Breakdown separately.

Both can pass when a task depends on an unlisted task in a later PR. Under §2.3's "absent id counts as satisfied" rule, the dependent task runs too early.

Only `/read-plan-tasks validate-projection` catches this.

**Run all three once per invocation**, with or without PR labels. Never repeat them per task, per PR or on retry.

The last two pass when the plan omits the PR Breakdown or uses the literal "Single PR." marker.

A later manual edit can introduce circular dependencies, dependencies on missing tasks or PRs, or duplicate IDs again.

On a non-zero exit, stop and report the stderr diagnostic. Fix the plan before running again.

### 1.4. Worktree setup (only when the developer explicitly asked for a worktree, §1.2)

Follow [`references/worktree-setup.md`](references/worktree-setup.md) to create the worktree and symlink files. Without a worktree, omit the merge-back reminder from the batch-end package.

### 1.5. Resolve the PR-labels (only when the arg is a PR-label)

Load [`references/pr-awareness.md`](references/pr-awareness.md) for label resolution and per-PR branch creation. Resolve every `PR-N` argument to its task IDs before §2 creates any entries.

### 1.6. Capture the full-suite baseline (only when §1.2's repo-green gate is on)

Load [`references/full-suite-baseline.md`](references/full-suite-baseline.md) for the commands, their order and how to handle results.

## 2. Seed the whole tasklist upfront, in execution order

Before dispatching anything, use [tasklist](../tasklist/SKILL.md) to create all the tasklist entries in execution order, even for a one-task plan.

List **tasks first, then batch-end reminders** for each batch. Reminders apply after the last task finishes.

Include **every** PR in a PR-label list. List PR-1's tasks and reminders, then PR-2's tasks and reminders, and so on.

The per-PR loop never repeats this step.

### 2.1. One entry per task

Create one entry per resolved task ID. Mark the first `in_progress` and all others `pending`.

On a PR-label run, start each subject with its label, as in `PR-2 · 5. <task title>`.

Track **only status** in the tasklist. Store attempt counts, gate outcomes and fix SHAs in the JSON state file (§2.3) for the verdict script and Stop hook.

### 2.2. One reminder per batch-end step this run will perform (they survive compaction)

After listing each batch's tasks, add a **separate** `[Reminder]` for each enabled batch-end step per [tasklist](../tasklist/SKILL.md).

A shared `completed` flag would hide skipped or failed steps.

**Omit steps disabled in §1.2**. Record the skip only in the §8.4 package.

```
§8.1 (push, record the branch) - always seed
§8.1 (plan-ID leak check, right after the push) - always seed
§8.2 (quality-gate tail) - seed only when quality_gate.wanted
§8.3 (repo-green gate) - seed only when repo_green_gate.wanted
§8.4 (re-push, open the PR, package) - always seed
```

Number the entries `Batch-end <i>/<N>` in the order above.

`N` counts the applicable steps (3, 4 or 5). `i` gives the step's position in that sequence.

Prefix each with the owning `PR-N ·` on a PR-label run.

Mark each entry `in_progress` when its step starts and `completed` when it finishes. Complete the push reminder as skipped only when `get-push-route.py` prints `by-hand`.

Omit run-specific values like `BATCH_BASE_SHA` from subjects so you can create entries upfront.

### 2.3. Write the state files and notes.md - now, then keep them current

Create both artifacts **immediately after adding §2.2's reminders**.

- **One JSON state file per unit** for scripts and hooks to read.
  - `/tmp/implement_<session_id>.json` on a plain `<task-ids>` run.
  - On a PR-label run, create `/tmp/implement_<session_id>_pr<n>.json` for **every label now** (`_pr1`, `_pr2`, …).

- **`<scratchpad>/notes.md`** for blocked-task notes (§5.5), per [scratchpad](../scratchpad/SKILL.md).

Load [`references/state-file.md`](references/state-file.md) for the state file format and field definitions.

**Update both artifacts** with every status change, attempt, verdict, report path and block. Only data on disk survives compaction or termination.

Restart interrupted tasks with a fresh state file unless the previous phase is `watching`. That phase means the session closed during the nested watch.

Report it as "interrupted", write phase `presented`, and resume nothing, per [`references/watch-after-push.md`](references/watch-after-push.md).

## 3. Start a unit (once per PR, or once for a `<task-ids>` run)

Run §3 once before each unit's first dispatch. Never repeat it mid-loop.

### 3.1. Check out this unit's branch - once, here, by the orchestrator

**Only the orchestrator ever creates or switches a branch.**

Every task in the unit commits on the branch this step leaves checked out.

On a plain `<task-ids>` run, stay on the current branch.

On a PR-label run, ask once. Under `--auto`, run the script and follow its answer without asking.

```bash
~/.claude/skills/implement/scripts/need-git-checkout.py <plan-file> <PR-N>
```

For `no`, dispatch this PR's tasks on the current branch. For `yes`, create its branch now per [`references/pr-branch-creation.md`](references/pr-branch-creation.md).

### 3.2. Capture `BATCH_BASE_SHA`, then recap what it sits on

Capture HEAD as `BATCH_BASE_SHA` **after** §3.1's checkout so the batch uses that branch as its baseline.

Save it as `batch_base_sha` in this unit's state file for §5 and §8.

Recap the work this unit builds on, in 3-5 lines, from `git log <base-branch>..HEAD`.

**Read the commit messages**. Open the diff only when the message omits the reason for a change.

Don't dump the log into chat.

### 3.3. Match this unit's task-ids

Match each task ID exactly against the numeric prefixes of the plan's task headings.

If a prefix matches multiple headings, stop and report the plan change. §1.3's `/read-plan-tasks validate-tasks` already ruled out duplicate IDs. Never guess the heading.

### 3.4. Activate a task

As each task becomes active, the orchestrator performs only these actions between dispatches.

- Use `tasklist_update` to mark the task `in_progress`. Keep sub-steps out of the tasklist.
- Add a **breadcrumb** that lists the task's sub-steps, such as the plan's acceptance-criteria titles.
- **Claim its tracker issue** per [`references/issue-start.md`](references/issue-start.md). Continue even if the tracker fails.
  - Only when the plan's tracker passes that file's access gate.
  - Only when the task's `### PR-N.` entry has a non-empty `**Issue**:` field, or a legacy `**Linear**:` field until 2027-03-19, with no outcome recorded in `notes.md` yet.

**The subagent manages the checklist file.** The orchestrator supplies only the `<run-label>` key.

For `tdd-green-coder` (§4.0), §4.1 uses `/tmp/tdd-green-coder_substeps_<run-label>.md`. `~/.claude/agents/tdd-green-coder.md` defines the path, contents and how to resume on re-dispatch.

Edit that file and this section together.

`direct-coder.md` has no cycle to log and uses no checklist.

### 3.5. Mid-flight sub-steps

If the subagent identifies a helper or drift mid-task, it adds RED-GREEN lines after the current checklist step and reports the deviation (§4.4).

## 4. Dispatch the task subagent

### 4.0. Pick the lane, per task

Run `/read-plan-tasks planned-tests <plan-path> <task-N>` before dispatch. Non-empty stdout selects `tdd-green-coder` (§4.1). Empty stdout selects [`direct-coder`](references/direct-coder-dispatch.md).

See [dispatch-and-verify-agents](../dispatch-and-verify-agents/SKILL.md) for the rationale.

For `tdd-green-coder`, run the [test-driven-development skill](../test-driven-development/SKILL.md) chain innermost layer first. Use three dispatches per layer. Only `tdd-red-verifier` judges RED. Treat ungrouped work as one layer.

Exit 1 means the task section is malformed. Stop under §1.3 before choosing a lane.

For §5.4's `run-tasks-in-worktrees` wave, check every eligible ID and dispatch a separate batch per lane.

Spawn one fresh-context `agent(subAgent=<lane>, title=Implement task <N>: <task subject>)` per task in the background. Only background dispatch supports the Monitor cap.

Omit the model. The check-subagent-dispatch-policy hook enforces each agent file's model pin.

Set `Monitor` to its maximum timeout of 30 minutes (`timeout_ms: 1800000`).

On expiry, call `TaskStop` on the subagent. Record the resulting `timeout` and handle it like a `fail` (§5.2).

Load [`references/coder-metrics-check.md`](references/coder-metrics-check.md) before the first dispatch that needs it. Coders cannot spawn the inspector, so build the tool map and relay their `ask` records.

Both coders run `comment-gatekeeper` before every commit that adds a comment. See [`references/comment-gate.md`](references/comment-gate.md) for acceptance rules.

`tdd-green-coder.md` and `direct-coder.md` define each lane's workflow. Supply only the task data below in the prompt.

### 4.1. Context contract - tdd-green-coder lane

For a TDD dispatch, follow `references/tdd-dispatch-inputs.md`.

### 4.2. Mid-execution design forks - the subagent never spawns a reviewer

`tdd-green-coder.md` defines how to resolve design forks the plan left open. The subagent reports only the outcome (§4.4), a Deviation for **soft** forks or `blocked` for rare **hard** forks.

### 4.3. Routing mid-execution discoveries

For work outside the task, `tdd-green-coder.md` defines **Drift** (fix in place), **abstract-in-place** (express in code) and **Scout** (report without fixing).

`direct-coder.md` uses only Drift and Scout.

Route **only Scouts and Deviations** by kind per [`references/unplanned-addition-routing.md`](references/unplanned-addition-routing.md).

The gate converts a Scout within the goal to a finding with `**Scout task**: #<id>` and deletes the task. Scouts outside the goal remain for the human.

### 4.4. Report back

Whenever a worker reports back, [preserve its manual proof and TDD RED evidence](references/delivery-evidence.md) before another dispatch or worktree cleanup.

The agent file (§4.0) defines the report fields.

- **Commits** lists the SHAs §5.1 resolves.
- **Scouts** lists the `[Scout]` items to file per §4.3.
- **Blocked on** appears only for a `blocked` `Status` and names what clears the block (§5.2).

## 5. Accept, retry & advance (orchestrator)

Use the subagent's report to advance the loop. §8.2 reviews the diff once at batch end.

### 5.1. Accept the result - the reported commits exist

**The orchestrator does not repeat the subagent's verification.** It reruns nothing, reads no checklist and dispatches no reviewer.

Confirm that every SHA under **Commits** (§4.4) resolves to a commit.

```bash
git cat-file -e <sha>^{commit}
```

Run this once per reported SHA. Exit 0 confirms existence only. Check the corresponding artifact or diff against the assigned unit before acceptance.

- For `done` with every reported SHA resolved, record the attempt in §5.4.
- For `done` with a missing SHA or none reported, follow §5.2.

A `blocked` report (§4.4) or a §4 timeout skips the check and goes straight to §5.2.

### 5.2. On failure or a block - record the attempt, obey the verdict

Use this procedure for a missing commit (§5.1), a §4 timeout or a `blocked` report (§4.4).

Follow [`references/failure-and-halt.md`](references/failure-and-halt.md) to record the attempt, load `debug-standards`, run `implement-loop-state.py` and follow its `retry`, `stuck` or `halt-budget` verdict.

The reference defines the verdicts and attempt fields.

### 5.3. On `stuck` - mark terminal, chain-abort dependents, advance

When `implement-loop-state.py` returns `stuck` (§5.2), follow [`references/failure-and-halt.md`](references/failure-and-halt.md).

Mark the task terminal, chain-abort all transitive dependents, mark the plan `[Blocked]` and choose the next task if available.

### 5.4. On an accepted `done` - advance

Record the attempt with `result: "pass"`, `signature: "n/a"`.

Before calling the verdict script, set `status: "done"` and `reason: "done"` in the state file. Keep the task `in_progress` if more chunks remain (§4.1).

The script selects by `status` and would dispatch a passed task again if left `pending`.

Only after accepting the final chunk, mark the plan `[Done]` (§6), file the subagent's `[Scout]` items (§4.3) and use `tasklist_update` to mark the task `completed`.

Run `~/.claude/skills/implement/scripts/implement-loop-state.py <state-file>` and obey the verdict:

- **`next-chunk`**. The `task` field names an `in_progress` task that passed a chunk. Dispatch its next chunk (§4.1).
  - If that was its last chunk, mark it `done` and rerun the verdict instead.

- **`next-task`**. Repeat §3.4 for the ID in `task`. Skip §1, §2 and §3.1-§3.3.
  - **When `stack.wanted` is true, use the next ID in `stack.order` instead**. Dispatch it alone. See "Stacked mode is strictly sequential" in `stacked-by-task.md`.

  - When `--eligible-set` returns several IDs, load `run-tasks-in-worktrees` and dispatch them together.
    - The skill defines its four inputs. Use the unit branch's HEAD when that group of tasks starts as its base. Never use `batch_base_sha`.

    - Before each spawn it writes `in_progress`, `branch` and `worktree_path` to this state file.

- **`wait`**. A sibling hasn't reported yet. Neither dispatch nor halt. Rerun the verdict when its report arrives.
- **`gates`**. Every task in the unit is `done`. Set `phase: "gates"` and go to §8.
- **`halted`**. Every task is terminal (blocked or stuck), or a dependency deadlock within the unit leaves pending tasks with unsatisfied `depends_on`. Go to §5.5.

- **`halt-budget`**. The unit exhausted its dispatch budget. Go to §5.5.

**Only the script decides `wait`, `halted` or `gates`**. Never infer a verdict from "the queue looks empty."

### 5.5. Halt - stop where you stand and wait for the human

Follow [`references/failure-and-halt.md`](references/failure-and-halt.md) for halt conditions, the state file phase, blocked-task entries in notes.md, steps to skip and when to lift the halt.

## 6. Status markers (plan task title)

**Only the orchestrator edits these markers.**

Before editing status, load [`task-status-markers`](../task-status-markers/SKILL.md) for marker names, placement and meaning.

### PR-level status markers (PR Breakdown heading, PR-label runs only)

At each PR's §8.1, add the `[<status>]` prefix to its PR Breakdown heading. Use only `[Done]` and edit inline, never by script.

Follow "Branch record & PR-level status marker" in `references/batch-end-pr-branch-record.md` for format and timing.

On a stacked run, also write each task heading's layer `**Branch**:` field at §8.1 per [`references/stacked-by-task-batch-end.md`](references/stacked-by-task-batch-end.md#where-the-branch-gets-recorded).

## 7. Commit model

The subagent makes **at least one commit per task**.

In the TDD lane, `tdd-red-verifier` commits RED and `tdd-green-coder` commits GREEN for each layer. Commit refactors separately per `commit-standards`.

In the direct-coder lane, make one commit per logical change per `direct-coder.md`.

The subagent sends Scouts to the orchestrator (§4.3) without committing them.

Never invoke `/refactor-check`, `/compare-plan-and-tests` or `/quality-gate` automatically **mid-task**. Leave those calls to the user or §8.2's batch-end quality-gate tail.

## 8. Batch end - push, PR, quality gate, repo-green gate & package

Start only when §5.4's `gates` verdict sets `phase` to `gates`.

Run the batch-end steps over `<BATCH_BASE_SHA>..HEAD`, then present the batch for asynchronous review.

- [Instruction] Right after §8.1's push and before either gate, run `~/.claude/skills/implement/scripts/check-plan-id-leaks.py --base <BATCH_BASE_SHA>`. Commit and re-push a fix for each reported line until the command exits 0.
  - [Why] Reviewers cannot decode `UTAC-<n>`, `DTAC-<n>` or `T<n>` IDs from an uncommitted plan.

  - [Example] Bad: `// UTAC-9 T4`. Good: the rule in plain language, or a committed doc cited as `// UTAC-4 - docs/designs/<doc>.md#utac-4`.

**Run §8.1, §8.2, §8.3 and §8.4 in order**. Finish each stage before starting the next.

- **§8.1. Push the branch and record it.** Always push unless `~/.claude/skills/implement/scripts/get-push-route.py` prints `by-hand` (main/master). No PR exists yet.

- **§8.2. Run the quality-gate tail** unless disabled in §1.2. Run `/quality-gate` once with this unit's task IDs and §1.2's auto-fix flag.
  - The human handles unapplied findings via `/address-verdicts`.

- **§8.3. Run the repo-green gate** once per unit unless disabled in §1.2. Run full lint and tests across the repo and repeat fixes until green.
  - [commit-standards](../commit-standards/SKILL.md) does not require a green suite on every commit.

- **§8.4. Re-push gate fixes, write the delivery report, open the PR via the pr-creator agent, package and finalize.** Every delivery requires a report. Only the PR is opt-in.

**After §8.4 prints the last unit's package**, if §1.2 enables watching, set `phase` to `watching` and run `watch-pr` as a nested watch.

Write `presented` only after its CI outcome block per [`references/watch-after-push.md`](references/watch-after-push.md).

Open the PR last so you write its description once using the final diff and gate evidence. Never refresh it. Keep this order for each stacked PR.

Only `/quality-gate`'s `compare-plan-and-tests` step checks planned tests against the batch's final state and writes missing tests.

**Load [`references/batch-end-review.md`](references/batch-end-review.md) on entry to §8**. Compaction may discard earlier reads.

It defines dispatch contracts, package contents, Finalize order and §5.5 halts for a red repo, failed push or failed PR dispatch.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) illustrates this workflow for humans. Don't load it. The steps above take precedence. Regenerate the diagram whenever the flow changes.
