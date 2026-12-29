---
name: implement
description: "Execute approved plans end-to-end using the session tasklist. Trigger: /implement [id(s)] or natural language (\"let's implement that\", \"implement this plan\") for a plan file or a plan approved in chat."
words-budget: 4096
---

## Usage

```
/implement <task-ids> | <PR-label(s)> [--auto] [--stacked-by-task] [--watch | --no-watch] [--watch-auto-solve | --no-watch-auto-solve]
```

Use [after-deploy resume](references/after-deploy-resume.md) when a delivery message says "merged" or "deployed" or `watch-pr` hands off a deployment.

See §1.2 for watch flags and defaults.

During task execution, `--auto` uses supplied answers or defaults. If neither exists, it stops and names the missing decision.

`<task-ids>` selects plan headings by unique numeric prefix. Separate IDs with comma-space.

`<PR-label(s)>` selects tasks from the plan's PR Breakdown, e.g. `PR-1, PR-2`. Load [PR selection](references/pr-awareness.md) for these arguments.

For `validate-delivery-report <arguments>`, run `scripts/check-delivery-report.py` with the supplied arguments. Return the diagnostics and exit status. This standalone validation does not start plan execution.

Write `delivery-report_<slug>.md` in the working directory only after `/implement` finishes or the user explicitly requests a report. Report routine checks in chat.

## Execution model - orchestrator + per-task subagents

`/implement` runs asynchronously and hands the finished commits to the human for batch-end review.

- **Orchestrator**. Only this session starts subagents. Check setup, manage the tasklist, assign tasks, verify commits and report at batch end. Keep only coordination context.

- **Task subagent**. Start fresh per task. Read the plan, any spec and `git log`. Ignore session history. Follow §4.0's procedure, verify, commit and report.

Use Sonnet for coders, a stronger orchestrator and each reviewer's configured model.

This session is the sole coordinator. Serialize queue changes, plan edits, branch records, per-unit checkpoints, integration and publication. Give each PR one owner. Workers edit only their assignments and report results to the coordinator.

### Two delivery shapes, chosen at §1.2 - never by the plan

A **unit** is one `PR-N` entry, or the `<task-ids>` run when the plan has no PR Breakdown.

**Not stacked** is the default. Each unit gets one PR with commits for its tasks.

**Stacked** delivery requires an explicit request. Each task gets a PR in the same stack. Run tasks sequentially in the approved order.

Both modes use the same plan. See [`references/stacked-by-task.md`](references/stacked-by-task.md) for the selection rules.

### Schedule the selected units

Run §1 and §2 once, then §3 through §8 per unit. Only merge mode permits concurrent PRs. Keep native stacks and `--stacked-by-task` linear and sequential. See [PR selection](references/pr-awareness.md) for labels and mode selection.

At startup after pre-flight, on authorized resume, on each completion and whenever capacity changes, reconsider ready PRs and tasks together in plan order. Start even one newly ready assignment while unrelated work runs. Diagram rounds impose no waits.

- Verify permissions, gates, external prerequisites and parent results. Recheck these, recorded branches, pushed tips and draft bases before integration and publication. Hold descendants of changed parents until revalidated.

- Run [loop state](scripts/implement-loop-state.py) with `--eligible-set <state-file>` per active unit. Respect its budget, pending IDs and dependencies.

- When `stack.wanted` is true, follow [sequential layers](references/stacked-by-task.md#stacked-mode-is-strictly-sequential) even for PR labels. Skip `coordinate` throughout. Each layer has its own destination.

- For other PR labels, run [schedule-ready-work.py](scripts/schedule-ready-work.py) `coordinate` with [authorized, eligible assignments](references/scheduling.md). Dispatch only the new assignments it returns. A checkout alone never authorizes work.

- Have [swarm](../swarm/SKILL.md) coordinate disjoint work through [dispatch-and-verify-agent](../dispatch-and-verify-agent/SKILL.md). Check paths, callers, outputs and ownership across active and proposed work. Serialize conflicts. Hold unknowns.

- Check [headroom](../../scripts/check-machine-headroom.py) during ramp-up, on capacity changes, before dispatch and immediately before heavy work.
  - Check client slots, disk and each task’s [resource estimate](../../formats/plan/references/plan-task-details-and-decisions.md#task-fields). Follow the [worker limits](references/scheduling.md).
  - Count each CPU slot once. Run cheap checks first.
  - If a task outgrows its estimate, stop starting heavy work. At the next safe checkpoint, keep edits, release idle resources and requeue with a revised estimate.

- On refusal or unknown capacity, preserve workers and results. Queue without penalty. Retry with bounded delays and attempts even without a completion. Report the reason and remaining holds.

### Chain-abort, with no human gate

- **Blocked on human action**. Record any blocker only the human can resolve, such as missing access, an upstream API outage or an open decision. Never guess.
  - Continue until no independent tasks remain (§5.5).

- **Failed verification**. Follow §5.2 to retry the failed step. Report persistent failures.

## Skills to load

- `proof-standards`

## 1. Pre-flight (orchestrator)

Keep caller-owned checkouts intact. [Git-worktrees](../git-worktrees/SKILL.md) manages disposable checkouts.

Start each admitted unit at §3. Never repeat pre-flight or reseed the tasklist for each PR.

**Before each slow step in §1.4-§1.6, create a tasklist entry** for worktree creation, dependency installation or build, or baseline capture. Mark it `in_progress` at the start and `completed` at the end.

### 1.1. Locate the plan (and spec)

For a plan approved in chat, record the approved tasks with [tasklist](../tasklist/SKILL.md). Use [dispatch-and-verify-agent](../dispatch-and-verify-agent/SKILL.md) for one assignment and [swarm](../swarm/SKILL.md) for a group. Keep dependency order.

Keep the approved scope and verification, then report the results.

Use an explicit plan path when supplied. Otherwise search only the current directory's top level.

```bash
ls -1 plan_*.md spec_*.md 2>/dev/null
```

Resolve candidates without prompting. Defer any ambiguity to §1.2's plan-pick question, which has no default.

- **One plan and one spec**. Use both and print the resolved paths.
- **Multiple plans or specs**. Number the matches in the plan-pick question. Pair each plan with the spec sharing its `<slug>`.
- **No plan**. Request the path in §1.2. If none is provided, **stop before execution** and name `to-plan` as the way to create a plan.
- **Plan without a spec**. Proceed with the plan alone.

  Load [test standards](../test-standards/SKILL.md) before each task. Record deviations after each task and keep the plan and tasklist aligned using [task status markers](../task-status-markers/SKILL.md).

When a task starts, §3.4 assigns its PR issue to the user and sets it In Progress without asking. This is `implement`'s only tracker write.

`plan-to-issue-tracker` handles all other writes. `implement` does not check for differences between the plan and tracker.

### 1.2. Pre-flight defaults, stated - never asked

Before dispatch, state all chosen options in one chat block so the developer can correct assumptions without a pre-flight interview.

Use the listed defaults unless the developer already chose otherwise. Neither defaults nor `--auto` grant permission to publish.

- **Isolation.** Use §1.4 for every scheduled checkout. Provision a separate caller-owned checkout only on request.

- **PR at batch end.** Record the requested delivery and authority to push and open drafts separately. Hold any required remote action without permission.
  - Skip the PR when the repo's CLAUDE.md calls for direct commits to the default branch without a PR, as in a sole-maintainer repo.
  - Resolve the ticket ID per [create-pr](../create-pr/SKILL.md) without asking. If unresolved, omit it and say so in the block.

- **Stacked delivery**. Default to one PR per unit. See "Two delivery shapes" above.
  - Load [`references/stacked-by-task.md`](references/stacked-by-task.md) only on explicit developer request. It defines layer order and two gates that can override the request.

- **Open layers.** Warn if a chain would exceed four open PRs. Keep the fifth queued until a layer lands and the base is verified. Independent chains have separate limits.

- **Quality-gate batch-end tail**. Run `/quality-gate` in §8.2 with auto-fix by default.
  - For auto-fix, pass `--auto`. A fresh judge marks findings Fix or Skip. Apply every Fix, review the commits once and report results.

  - Without auto-fix, pass `--report-only`. Apply only findings about missing planned tests. Leave the rest for the developer.

- **Repo-green gate at batch end**. Enable it by default for each PR only if the [local full-suite policy](../test-standards/SKILL.md) permits a local run. Decide independently of the quality gate.
  - When ineligible, run focused tests locally and use PR CI for the full suite when available.
  - When eligible, run both §1.6's baseline and §8.3's gate unless the developer opts out. The gate needs the baseline to classify pre-existing failures.

- **Watch CI after the last push**. Default to watching and auto-solving review threads, including under `--auto`. Use `--watch` or `--no-watch` to override watching.
  - Only when watching, apply `--watch-auto-solve` or `--no-watch-auto-solve`. Disabling quality-gate auto-fix leaves watch auto-solve enabled.
  - The `by-hand` push route starts no remote CI. Exclude units with `pr.wanted: false` even if their branch push starts CI.
  - With watching off, a `by-hand` push or no eligible PR, skip the watch and CI outcome block. Write `presented` at §8.4 step 7.
  - Otherwise follow the [watch procedure](references/watch-after-push.md) after the last push and package, or after a halt for PRs already opened.

- **Base ref**. Default to the output of `~/unix-utils/configs/agents-cli/scripts/resolve-base-ref.py`.

  For an explicit branch override, validate the literal with `git check-ref-format "refs/heads/<branch>"`.

  Check `refs/heads/<branch>` first. If it is missing, check `refs/remotes/origin/<branch>`.

  Stop if neither exists. Save the exact Git ref and the literal override in the state file for batch-end PR dispatch.

Group and record clarifications without defaults via [interview-for-decisions](../interview-for-decisions/SKILL.md). See [client question tools](../personal-environment/SKILL.md).

- **Plan pick**, only when §1.1 found multiple candidates.
- **Plan path**, only when §1.1 found no plan. Stop if the path is still missing (§1.1).

Under `--auto`, skip both questions. If a decision is missing, stop before dispatch with an error naming `plan pick` or `plan path`.

Record all choices for §2.3 to save in the state file.

### 1.3. Validate dependencies before execution

For a `Milestone:` plan, verify `Entry requirements` against the collection's local index, even for a single task. Stop if either is missing. Hold each affected item until its outside dependencies are satisfied.

Run all three checkers on the resolved plan before §2 creates any entries.

```bash
~/unix-utils/configs/agents-cli/scripts/read-plan-tasks.py validate <plan-file>
```

The first two checks validate the task and PR graphs separately. The projection check catches missing PR dependencies.

Validate once per plan revision. Repeat on a rebuilt plan or changed graph before scheduling. Do not repeat for each unchanged unit or retry.

The last two pass when the plan omits the PR Breakdown or uses the literal "Single PR." marker.

A later manual edit can introduce circular dependencies, dependencies on missing tasks or PRs, or duplicate IDs again.

On a non-zero exit, stop and report the stderr diagnostic. Fix the plan before running again.

### 1.4. Prepare isolated worktrees

Use [git-worktrees](../git-worktrees/SKILL.md) for each disposable PR and private task checkout, even a single ready branch. Reserve the checkout and peak extra checkouts together before starting. Pass reserved slots to nested helpers. Queue the whole request if it cannot fit.

Keep separate branches and indexes on verified bases. Never touch unowned staged changes. Use a clean isolated checkout or hold the assignment. Never fall back to the main checkout. For a caller-supplied checkout, follow [worktree setup](references/worktree-setup.md).

### 1.5. Resolve the PR-labels (only when the arg is a PR-label)

Load [`references/pr-awareness.md`](references/pr-awareness.md) for label resolution and per-PR branch creation. Resolve every `PR-N` argument to its task IDs before §2 creates any entries.

### 1.6. Capture the full-suite baseline (only when §1.2's repo-green gate is on)

Load [`references/full-suite-baseline.md`](references/full-suite-baseline.md) for the commands, their order and how to handle results.

## 2. Seed the whole tasklist upfront, in execution order

Before dispatch, use [tasklist](../tasklist/SKILL.md) to create all entries, even for one task.

List **tasks in execution order, then reminders** for each batch. Reminders apply after its last task finishes.

Include **every** requested PR upfront in label order. Never repeat this step per PR.

### 2.1. One entry per task

Create one entry per resolved task ID. Keep it `pending` until dispatch.

On PR-label runs, prefix each subject with its label, as in `PR-2 · 5. <task title>`.

Track **only status** in the tasklist. Store attempt counts, gate outcomes and fix SHAs in the JSON state file (§2.3) for the verdict script and Stop hook.

### 2.2. One reminder per batch-end step this run will perform (they survive compaction)

After each batch's tasks, use [tasklist](../tasklist/SKILL.md) to add a **separate** `[Reminder]` per enabled batch-end step.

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

#### State file schema

Each state file has exactly this shape:

```json
{
  "version": 4,
  "session_id": "<session_id>",
  "slug": "<slug>",
  "pr_label": "",
  "phase": "tasks",
  "start_sha": "<HEAD before this run touched anything>",
  "batch_base_sha": "",
  "base": { "ref": "<Git ref chosen in pre-flight>", "branch_override": null },
  "tasks": [{ "id": "1", "status": "pending", "depends_on": [], "branch": "", "worktree_path": "" }],
  "attempts": [],
  "gate_dispatches": 0,
  "baseline": { "log_path": "", "failures": [], "inventory": [] },
  "repo_green_gate": { "wanted": true },
  "quality_gate": { "wanted": true, "auto_fix": true, "reports": [] },
  "worktree": { "created": false, "path": "", "branch": "" },
  "pr": { "wanted": false, "ticket": "" },
  "watch": { "wanted": true, "auto_solve": true },
  "stack": { "wanted": false, "order": [], "refused": "" }
}
```

#### Field meanings

- Set `start_sha` to the result of `git rev-parse HEAD` at run start. Use the same value for every unit.
- Leave `batch_base_sha` at `""` until the unit starts (§3.2). A dependent PR's base does not exist until its parent is ready.

- Seed `base.ref` with the Git ref chosen in §1.2 and `base.branch_override` with the exact explicit branch name, or `null` for resolver output.

  On resume, recover both choices from the original pre-flight record if the state file lacks `base`.

- Create one `tasks[]` entry per resolved task ID in the unit. For per-task stacks, [declare the batch](references/stacked-by-task.md#stacked-mode-is-strictly-sequential) first. Set status to `"in_progress"` at dispatch.
  - Set `branch` for a stack layer or per-task worktree. Set `worktree_path` only for a per-task worktree.
  - Copy `worktree`, `pr`, `repo_green_gate.wanted` and `quality_gate.wanted` from §1.2.
  - `quality_gate.auto_fix` is §1.2's auto-fix choice, default true, read only when `wanted` is true.

- Request `task-dependencies PLAN` from [read-plan-tasks](../read-plan-tasks/SKILL.md) once per validated plan. Require one row per selected task and stop on parser failure.

  - Each row is `Task N<TAB>Task A,Task B`. Convert the second field to bare ids such as `["3", "5"]`, or `[]` for an empty field.
  - Set `depends_on` now. Without it, `implement-loop-state.py` selects the lowest ID first and cannot check dependencies.

  - Keep every dependency ID. The scheduler checks tasks inside the unit. §3.1 verifies outside prerequisites before dispatch.

- `stack.order` is this unit's confirmed layer order (§1.2). When `stack.wanted` is true, §3.4 follows this order, overriding the script's ordering based solely on dependencies.
  - Keeps its default unless the developer explicitly asked for stacked delivery (§1.2).

- `stack.refused` names the check that forced `wanted: false` despite a request for stacked delivery (`""` if no check did), so the batch-end report can explain why.

- `pr_label` is `""` on a plain run, else the `PR-N` that file belongs to.
- §5.2/§5.4 append `attempts[]` entries as `{ "task", "n", "result", "signature", "at" }`.
- `watch.wanted` and `watch.auto_solve` store §1.2's watch choices. Both default to true. Read `auto_solve` only when `wanted` is true.
  - Use phase `watching` for the last unit's nested watch after printing the package and before writing `presented`. See `watch-after-push.md`.

- `baseline.log_path` and `baseline.failures` come from §1.6, empty when `repo_green_gate.wanted` is `false`.
- Copy §1.6's **Suite inventory** verbatim into `baseline.inventory` for comparison at §8.3. Leave it empty when `repo_green_gate.wanted` is `false`.

**Update both artifacts** with every status change, attempt, verdict, report path and block. Only data on disk survives compaction or termination.

On authorized resume, reconcile saved work with live workers, refs, remote state and [git-worktrees](../git-worktrees/SKILL.md) before retrying. Reuse each verified result once. For an interrupted `watching` phase, follow [watch after push](references/watch-after-push.md).

## 3. Start a unit (once per PR, or once for a `<task-ids>` run)

Run §3 once before each unit's first dispatch. Never repeat it mid-loop.

### 3.1. Check out this unit's branch - once, here, by the orchestrator

Before checkout or dispatch, including on resume, check this unit's comma-separated task IDs against a [fresh public plan copy](../read-plan-tasks/SKILL.md).

```bash
~/.claude/skills/implement/scripts/check-pr-dependencies-ready.py --tasks <plan-file> <task-ids>
```

Hold this unit on failure. Outside prerequisites, including clarify tasks and PR gates, require `[Done]`. Plain task IDs use the verified current branch as their integration destination.

On a PR-label run, ask once. Under `--auto`, run the script and follow its answer without asking.

```bash
~/.claude/skills/implement/scripts/need-git-checkout.py <plan-file> <PR-N>
```

For PR labels, follow [branch selection](references/pr-awareness.md#branch-selection) for either answer. Only the coordinator prepares the destination. Use [PR branch naming](references/pr-branch-creation.md) only to derive a new name. Preserve checkouts and refs on conflict or uncertainty.

### 3.2. Capture `BATCH_BASE_SHA`, then recap what it sits on

Capture the prepared pre-edit HEAD as `BATCH_BASE_SHA` after §3.1. On resume verify and retain the original base so the diff includes earlier work.

Save it as `batch_base_sha` in this unit's state file for §5 and §8.

Recap the work this unit builds on, in 3-5 lines, from `git log <base-branch>..HEAD`.

**Read the commit messages**. Open the diff only when the message omits the reason for a change.

Don't dump the log into chat.

### 3.3. Match this unit's task-ids

Match each task ID exactly to its plan heading's numeric prefix.

§1.3's `/read-plan-tasks validate-tasks` ruled out duplicate IDs. If several headings match, stop and report the plan change.

### 3.4. Activate a task

For a plan without a spec, each worker tracks its own substeps. If you implement a task yourself, track its substeps in the live tasklist too.

Before each launch, recheck [readiness](#schedule-the-selected-units) and record the assignment's `in_progress` status, branch and worktree path in its unit state. Activate the task once.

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

Use [dispatch-and-verify-agent](../dispatch-and-verify-agent/SKILL.md) before every launch, including each TDD step, retry and review. Hold affected work on a failed check. Have [swarm](../swarm/SKILL.md) coordinate groups and handle pauses.

For `tdd-green-coder`, run the [test-driven-development skill](../test-driven-development/SKILL.md) chain innermost layer first. Use three dispatches per layer. Only `tdd-red-verifier` judges RED. Treat ungrouped work as one layer.

Exit 1 indicates a malformed task section. Stop before lane selection (§1.3).

Choose the lane separately for each eligible ID. Dispatch only in its verified checkout.

Spawn one fresh-context `agent(subAgent=<lane>, title=Implement task <N>: <task subject>)` per task. The Monitor cap requires background dispatch.

Omit the model. The check-subagent-dispatch-policy hook enforces each agent file's model pin.

Set `Monitor` to its maximum timeout of 30 minutes (`timeout_ms: 1800000`).

On expiry, request a stop through the client. Have [swarm](../swarm/SKILL.md) check the worker and all descendants. Record the `timeout` under §5.2. Keep overlapping work on hold until every stop is confirmed.

Both coders run `measure-quality-metrics.py --per-unit`. Prepare tools and relay any `ask` records before the first dispatch.

#### 1. Coder metrics tool map

The orchestrator builds the session tool map because coders cannot spawn the inspector.

Follow [measure-code-changes](../measure-code-changes/SKILL.md) to dispatch the inspector only if `/tmp/quality-metrics_<session id>.json` lacks an entry for this repo and base ref.

Include `session-id: <your own session id>` in the Optional block of every coder dispatch in either lane.

- The orchestrator owns the map. A coder using its own id would fall back to global tools.

Use the directory name immediately above `scratchpad` in the main session's scratchpad path for the coders' session ID, the implement state file's `session_id` and `<SESSION_ID>`.

Read the map once per run, never per task. Follow that skill's instructions for verifying the inspector's report and editing the tool detector.

#### 2. Asks

Coders report each tooling problem as an `ask` record in the Ask field. They never ask the human.

Follow [measure-code-changes](../measure-code-changes/SKILL.md) for repair and deferral. The main session fixes tools in every mode unless the user explicitly requests `defer`.

Never re-dispatch the task. The coder already committed to HEAD before the `ask`.

Fix the tool without asking. Assign a follow-up to rerun `--per-unit --files <those files>` on the committed files. Include the fix in its Context.

For explicit `defer`, run `detect-repo-metric-tools.py --repo <repo> --base <base> --session-id <id> --defer <tool>`. Use the `ask` record's exact `tool` value because the map matches strings literally.

A deferred metric receives a pessimistic score without blocking commits. Do not re-dispatch anything on `defer`.

#### 3. Claimed exceptions

A coder that claims an exception names the file, function, metric, saved split diff path, and split value under its report's Exceptions claimed field and in its commit body.

The coder saves the diff in CWD. Include each claim in the `/quality-gate` prompt for batch-end assessment per [metrics-review](../metrics-review/SKILL.md).

Both coders run `comment-gatekeeper` before every commit that adds a comment. See [`references/comment-gate.md`](references/comment-gate.md) for acceptance rules.

`tdd-green-coder.md` and `direct-coder.md` define each lane's workflow. Supply only the task data below in the prompt.

### 4.1. Context contract - tdd-green-coder lane

For a TDD dispatch, follow [the TDD inputs](references/tdd-dispatch-inputs.md).

### 4.2. Mid-execution design forks - the subagent never spawns a reviewer

`tdd-green-coder.md` defines how to resolve design forks the plan left open. The subagent reports only the outcome (§4.4), a Deviation for **soft** forks or `blocked` for rare **hard** forks.

### 4.3. Routing mid-execution discoveries

For work outside the task, `tdd-green-coder.md` defines **Drift** (fix in place), **abstract-in-place** (express in code) and **Scout** (report without fixing).

`direct-coder.md` uses only Drift and Scout.

Route **only Scouts and Deviations** by kind per [`references/unplanned-addition-routing.md`](references/unplanned-addition-routing.md).

The gate converts a Scout within the goal to a finding with `**Scout task**: #<id>` and deletes the task. Scouts outside the goal remain for the human.

### 4.4. Report back

Whenever a worker reports back, [preserve its manual proof and TDD RED evidence](#delivery-evidence) before another dispatch or worktree cleanup.

The agent file (§4.0) defines the report fields.

- **Commits** lists the SHAs §5.1 resolves.
- **Scouts** lists the `[Scout]` items to file per §4.3.
- **Blocked on** appears only for a `blocked` `Status` and names what clears the block (§5.2).

#### Delivery evidence

Keep proof at the delivery checkout root so it survives cleanup and later sessions.

##### Preserve returned manual evidence

When a worker returns, resolve each reported `proof_<slug>.md` relative to its checkout.

Until 2027-03-18, also resolve the legacy names `evidence_<slug>.md`, `manual-tests-evidences.md` and `evidences/` in older checkouts.

If the worker used a separate checkout, copy the report to the delivery checkout before cleanup or retry.

Use `proof_<unit>-<task>-<attempt>.md` for legacy names or names already used for different content. Reuse identical copies on retry.

Copy linked proof files into the delivery checkout and update the copied links to resolve there. Preserve the original execution SHA, date and outcome.

Record the destination in the delivery report. If you cannot verify a source or link, keep the worker checkout and report the proof gap.

A worker using the delivery checkout can return its existing path directly.

##### Preserve RED on return

- Whenever `tdd-green-coder` reports back, including retries, parallel tasks, work transferred from direct-coder and batch-end fixes, open the report's **Evidence** file immediately.

  - Read the current attempt's confirmed `=== RED ... ===` entry in `/tmp/tdd-green-coder_evidences_<run-label>.txt`.

- Capture the command, `exit:` line and failing test output as described below. Keep the RED run date and cite the corresponding GREEN commit from **Commits** once available.

  - The copy's commit stamp identifies the checkout when you copied the evidence. The entry describes the earlier failing run.

- If the confirmed entry was lost before copy, record `NOT PROVEN: RED entry - actual <N>/7 or unassessed, required <M>/7 - lost before copy`.

  - Preserve the agreed Required Score and any Actual Evidence Score that `proof-review` has independently established from surviving evidence. Pass surviving evidence for assessment if necessary.

  - For `NEVER-RED`, record why no failing run was available.

- Record each capture path or proof gap in the unit's scratchpad notes for §8.4. Keep the captured content in `proofs/`.

##### Run the agreed checks

Attempt each agreed pre-merge check. For service or infrastructure changes, run the affected components locally against remote production-like environments or mocks. Apply [proof standards](../proof-standards/SKILL.md) before using production variables.

If a missing capability prevents a check, file a task first. In work repositories, use `[Side][Recommended]` and a separate PR. Reserve `[Harness]` for unix-utils.

Then try the next-best proof. Record the shortfall as a nonblocking Important `NOT PROVEN` finding in the [delivery report](../../formats/delivery-report.md#open-items). Keep checks possible only after deployment pending.

##### Store captures

- Read `git rev-parse --short=7 HEAD` and use the first seven hex characters.

  - Append `-dirty` if `git status --porcelain --untracked-files=no` is non-empty in the checkout where the proof was captured.

- Write to `proofs/<slug>/<commit7>[-dirty]-<what>-<session8>.<ext>` in the delivery checkout.

  - Use the first eight characters of the writing session ID and a distinct filesystem-safe `what` per proof and attempt.

  - Stamp the worker checkout before cleanup. Preserve the copy and report in a durable delivery checkout outside disposable worktrees.

  - Keep the directory untracked for the lifetime of the worktree.

- Before writing any bytes, mask tokens, authorization and cookie headers, secrets and PII in the stream or in memory.

  - Inspect the masked content before saving it. Keep commands, exit codes and test names so the sanitized entry still shows what ran.

##### Write the delivery report

- At §8.4, write the [delivery report](../../formats/delivery-report.md) for final HEAD. Give each PR a distinct delivery slug. Keep the report untracked at the delivery checkout root.

- Pass each runnable item and its collected evidence to `proof-review`. Copy its independently assessed Actual Evidence Score. Keep checks that depend on the merge or deployment pending until runnable.

- From the delivery checkout, run `python3 <implement-skill-dir>/scripts/check-delivery-report.py delivery-report_<slug>.md`.

  - Re-capture every `stale` item, replace its report links with the new stamp and re-check.

  - For RED proof, reproduce the failure before the fix in isolation and verify the test passes at final HEAD. Record both contexts and stamp the final verification.

  - If a re-run is unavailable, use `NOT PROVEN: <item> - actual <N>/7 or unassessed, required <M>/7 - stale, ran against <commit>` and state why.
    - Use only an independently assessed score supported by surviving current evidence.

  - Resolve or record other checker findings before publishing the report.

- Clean up only verification worktrees and processes this run created, keeping `proofs/` and the report available.

  - Run the checker again after cleanup. Replace every occurrence of each dead link, including its changelog entry.

  - Use `NOT PROVEN: <item> - actual <N>/7 or unassessed, required <M>/7 - evidence link dead after cleanup`. Use only an independently assessed score supported by surviving current evidence.

## 5. Accept, retry & advance (orchestrator)

### 5.1. Verify commits and harness changes

After the final chunk, integrate private task branches in task order within their own PR. Wait for a single-base batch only within one PR. Never merge sibling PRs into each other.

After [swarm](../swarm/SKILL.md) confirms that checkout's writers stopped, rebase each private task branch onto its own destination before final checks and fresh review. Only for PR labels with `stack.wanted: false`, use [finish and prepare](references/scheduling.md#dispatch-and-integrate). Preserve the checkout and hold integration on conflict.

Have [dispatch-and-verify-agent](../dispatch-and-verify-agent/SKILL.md) verify each result and its evidence, even for a single task. Hold acceptance on a missing or failed check. Check each **Commits** SHA (§4.4).

```bash
git cat-file -e <sha>^{commit}
```

Exit 0 confirms existence only. Compare the artifact or diff with the assignment.

- Missing or unresolved commits go to §5.2.

- For personal harness changes, require a fresh [harness-reviewer](../../agents/harness-reviewer.md) PASS on the whole task after the final chunk. Send missing or failed verdicts to §5.2.

Record the integration base and reviewed commit. Recheck readiness and both tips under exclusive coordination. Only for PR labels with `stack.wanted: false`, send [integrate](references/scheduling.md#dispatch-and-integrate). Fast-forward only from the unchanged base to the exact accepted commit. If either tip moved, invalidate acceptance, reconcile and repeat checks and fresh review.

After integration, verify the destination contains that commit. Record completion once in §5.4. Ask [git-worktrees](../git-worktrees/SKILL.md) to clean up each eligible task independently after preserving proof and confirming inactivity. Report retained paths, branches and reasons.

Blocks and timeouts go directly to §5.2.

### 5.2. On failure or a block - record the attempt, obey the verdict

Follow [failure and halt](references/failure-and-halt.md) to record the attempt, load `debug-standards`, run `implement-loop-state.py` and follow its `retry`, `stuck` or `halt-budget` verdict.

### 5.3. On `stuck` - mark terminal, chain-abort dependents, advance

When `implement-loop-state.py` returns `stuck`, follow [failure and halt](references/failure-and-halt.md) to mark the task terminal, block transitive dependents and mark the plan `[Blocked]`. Apply §5.5 to the affected PR.

### 5.4. On an accepted `done` - advance

Record the attempt with `result: "pass"`, `signature: "n/a"`.

Before calling the verdict script, set `status: "done"` and `reason: "done"` in the state file. Keep the task `in_progress` if more chunks remain (§4.1).

Leaving a passed task `pending` causes redispatch.

Only after accepting the final chunk, mark the plan `[Done]` (§6), file the subagent's `[Scout]` items (§4.3) and use `tasklist_update` to mark the task `completed`.

Run `~/.claude/skills/implement/scripts/implement-loop-state.py <state-file>` and obey the verdict:

- **`next-chunk`**. Recheck readiness and resume only the named `in_progress` task in its existing checkout (§4.1).
  - If that was its last chunk, mark it `done` and rerun the verdict instead.

- **`next-task`**. Recheck [ready assignments](#schedule-the-selected-units), then repeat §3.4 for each admitted task. When `stack.wanted` is true, dispatch only the next verified ID in `stack.order`.

- **`wait`**. Wait within this unit. Recheck other units now and rerun the verdict when the sibling reports.

- **`gates`**. Every task in the unit is `done`. Set `phase: "gates"` and go to §8.

- **`halted`**. Every task is terminal (blocked or stuck), or a dependency deadlock within the unit leaves pending tasks with unsatisfied `depends_on`. Go to §5.5.

- **`halt-budget`**. The unit exhausted its dispatch budget. Go to §5.5.

**Only the script decides `wait`, `halted` or `gates`**. Never infer a verdict from "the queue looks empty."

### 5.5. Hold affected work

Apply [failure and halt](references/failure-and-halt.md) to the failed PR and hold its descendants. Account for their workers and preserve results. Continue unrelated verified PRs in merge mode.

On explicit pause, shared risk or uncertain impact, stop all dispatch. Have [swarm](../swarm/SKILL.md) account for every nested worker and subprocess. Preserve edits, refs and checkouts. Block integration, publication and cleanup until authorized recovery.

## 6. Status markers (plan task title)

**Only the orchestrator edits these markers.**

Before editing status, load [`task-status-markers`](../task-status-markers/SKILL.md) for marker names, placement and meaning.

### PR-level status markers (PR Breakdown heading, PR-label runs only)

At the unit's final verified §8.1 push, add `[Done]` to its PR Breakdown heading. Edit inline, never by script.

Follow "Branch record & PR-level status marker" in [the branch record](references/batch-end-pr-branch-record.md) for format and timing.

On a stacked run, also write each task heading's layer `**Branch**:` field at §8.1 per [`references/stacked-by-task-batch-end.md`](references/stacked-by-task-batch-end.md#where-the-branch-gets-recorded).

## 7. Commit model

The subagent makes **at least one commit per task**.

In the TDD lane, `tdd-red-verifier` commits RED and `tdd-green-coder` commits GREEN for each layer. Commit refactors separately per `commit-standards`.

In the direct-coder lane, make one commit per logical change per `direct-coder.md`.

The subagent sends Scouts to the orchestrator (§4.3) without committing them.

Never invoke `/refactor-check`, `/compare-plan-and-tests` or `/quality-gate` automatically **mid-task**. Leave those calls to the user or §8.2's batch-end quality-gate tail.

## 8. Batch end - push, PR, quality gate, repo-green gate & package

Start only when §5.4's `gates` verdict sets `phase` to `gates` for this unit. Before every push or draft change, verify authority, all prerequisites for that action, branch ownership, draft base, parent tips and a current independent review of the exact tip. Hold on missing or stale evidence.

Only the coordinator publishes. Record intent before each remote change and read back the result. On interruption, reconcile local and remote records before retrying. Never repeat verified publication.

Run the batch-end steps over `<BATCH_BASE_SHA>..HEAD`, then present the batch for asynchronous review.

- Right after §8.1's push and before either gate, run `~/.claude/skills/implement/scripts/check-plan-id-leaks.py --base <BATCH_BASE_SHA>`. Commit and re-push a fix for each reported line until the command exits 0.
  - Reviewers cannot decode `UTAC-<n>`, `DTAC-<n>` or `T<n>` IDs from an uncommitted plan.

  - Example. Bad: `// UTAC-9 T4`. Good: the rule in plain language, or a committed doc cited as `// UTAC-4 - docs/designs/<doc>.md#utac-4`.

**Run §8.1, §8.2, §8.3 and §8.4 in order**. Finish each stage before starting the next.

- **§8.1. Push the authorized branch and record it.** Follow the `by-hand` exception for main and master. No PR exists yet on a new run.

- **§8.2. Run the quality-gate tail** unless disabled in §1.2. Run `/quality-gate` once with this unit's task IDs and §1.2's auto-fix flag.
  - The human handles unapplied findings via `/address-verdicts`.

- **§8.3. Run the repo-green gate** once per unit unless disabled in §1.2. Run full lint and tests across the repo and repeat fixes until green.
  - [commit-standards](../commit-standards/SKILL.md) does not require a green suite on every commit.

- **§8.4. Re-push gate fixes, write the delivery report, open the PR via the pr-creator agent, package and finalize.** Every delivery requires a report. Only the PR is opt-in.

**After §8.4 prints the last unit's package**, if §1.2 calls for a watch, set `phase` to `watching` and run `watch-pr` as a nested watch.

When watching, write `presented` only after the CI outcome block per [`references/watch-after-push.md`](references/watch-after-push.md).

Open the PR last so you write its description once using the final diff and gate evidence. Never refresh it. Keep this order for each stacked PR.

Only `/quality-gate`'s `compare-plan-and-tests` step checks planned tests against the batch's final state and writes missing tests.

Reread §8 on entry after compaction.

### Push & branch record (§8.1)

**Start every batch end here, before either gate.**

1. **Check the push route.** A push needs its own permission even when `pr.wanted` is true.
   - For PR labels, work in the [assigned PR checkout](references/pr-awareness.md#branch-selection). Verify its branch and tip against the assignment before pushing. Hold on any mismatch.
   - Use [commit-standards](../commit-standards/SKILL.md) with `-u` and the literal name printed there by `git branch --show-current`.
   - **If `~/.claude/skills/implement/scripts/get-push-route.py` prints `by-hand`, skip every §8 push and continue.** `hooks/check-git-commands.py` blocks pushes to main/master.
     - The package prints `git rev-list --count @{u}..HEAD` (`<BATCH_BASE_SHA>..HEAD` when `@{u}` does not resolve) and `git push -u origin HEAD`.

   - A pushed branch with no PR is an ordinary outcome.
   - **On a stacked run**, [`stacked-by-task-batch-end.md`](references/stacked-by-task-batch-end.md) replaces this step.
   - **Halt on any push failure** per [`failure-and-halt.md`](references/failure-and-halt.md) §5.5. This includes a missing remote, a rejected non-fast-forward or missing credentials.
     - Name the failure, keep the state file, print nothing further.

1a. **Run `~/.claude/skills/implement/scripts/check-plan-id-leaks.py --base <BATCH_BASE_SHA>` until it exits 0** immediately after pushing and before either gate. Commit and re-push a fix for each reported line.
   - See §8 for the rule.

2. **After verifying the final layer or single PR push, record the unit branch** per [branch record](references/batch-end-pr-branch-record.md).
   - On PR-label runs, write the `Branch:` clause and PR-level `[Done]` marker.
   - **Halt at §5.5 on any failure here.**

Wait until Finalize to open the PR so its description includes evidence from both gates.

Keep `phase` at `gates`. The `hooks/check-unfinished-implement-units.py` hook blocks on `gates` so an early push cannot end the run.

### Optional gates (§8.2 and §8.3)

For each enabled gate, follow the [gate procedure](references/batch-end-review.md) in order.

- If §8.2 is disabled, continue to §8.3. Include "hard metrics not run (quality gate skipped by request)" verbatim in the package. A later run requires a manual `/quality-gate` invocation.

- If §8.3 is disabled, proceed to Finalize (§8.4). Record whether local full-suite policy or the developer's choice prevented the run.

### The review package (§8.4)

The human reviews this package once every task is `[Done]`. Unfinished units halt at §5.5.

- **Delivery report** - link to the changelog and checked proofs.

- **Per-task outcomes** - every task, all `done`, with its commit SHAs.
- **Dropped full-suite checks** (only when §8.3 was skipped) - each full-suite or repo-wide command from the plan that §4.1 removed from a task's instructions because the gate would normally run it.

- **Every verdict file path** `/quality-gate` produced (the merged `review_quality-gate_<branch>_<ts>.md`, carrying the metrics and planned-test entries, or the separate leg files when its merge failed).
  - Plus any leg it flagged as failed.

- **The quality-gate outcome** - one line per finding, never a bare id or count, plus its outcome and a one-line recap.
  - A merged finding reads `quality-gate#N [<lens>] (<file>:<lines>)`.

  - A finding on the fallback path reads `<lens>#N (<file>:<lines>)`.

  - Include the outcome, the commit SHA if any, and the reason or proof needed to retry if skipped, invalid or unresolved.

- **Missing planned tests**. On each run, list tests `compare-plan-and-tests` found missing on a separate line outside the finding list.

- **Every recorded `[Scout]` note** for pre-existing issues (§4.3, §8.3). Mark off-goal findings open. For in-goal findings, include the gate's recorded decision.
  - Leave items outside the goal in the tasklist for the human. The gate converts each item within the goal to a `[scout]` finding.
  - Locate the finding by `**Scout task**: #<id>` in the merged verdict. The gate may apply it and delete the task.

- **The literal diff range** - print `git diff BATCH_BASE_SHA..HEAD` with the SHA substituted.
- **"Unexpected extras"** - §8.3's runner's Fixed list: each commit it produced to reach green, with the failure that commit closed.
- **Repo-green result** - carries §8.3's verdict, its log path, and final pass/fail counts into the package.
  - Its Scout list of failures left unfixed because the batch didn't cause them.
  - List Unclassifiable failures separately when the suite inventory changed since baseline. Counting these as pre-existing could conceal a regression.

  - When §8.3 was skipped, state plainly that no repo-green pass ran this batch.

- **Retained worktrees.** Report the path, branch and reason for each checkout left for the user or held for recovery.

- **Tracker issues** - only when `notes.md` records a tracker outcome: each issue's URL and outcome, per [`issue-start.md`](references/issue-start.md)'s "Reporting".

### Degraded - modules that vanished mid-run

`implement` calls a module directly only to claim tracker issues (§3.4). Collect the remaining module failures from task subagent reports.

When an opt-in module fails mid-task, the subagent follows the user's fallback procedure and reports the failure.

For each report, include these details in the package's **Degraded** section.

- Name the failed module.
- Identify the affected task.
- Describe the fallback procedure used without the module.

When no subagent reported a degradation, the section reads `N/A - no module was in play`.

### The review notification - the package's closing block

Print this last to direct the reader to the work. Omit findings and all counts except the commit count.

Print, in this order:

- **Review starts at `<BATCH_BASE_SHA>`** - its short SHA plus that commit's subject line.
  - For each unit, use its own verified pre-edit tip. Unrelated PRs can finish in any order.
  - Reuse the recorded base when a unit resumes.

- **One line for the unit just finished**, carrying its label, its pushed branch, its commit count, and the PR URL when there is one:

```
PR-2 - branch `feat/parser/pr2` - 4 commits to review - https://github.com/<owner>/<repo>/pull/17
```

- The label is this unit's `<this-PR-label>`, or `this batch` on a plain `<task-ids>` run that has none.
- Run `git rev-list --count <BATCH_BASE_SHA>..HEAD` for the count. Never estimate it from task outcomes.
- The URL appears only when Finalize's opt-in PR step opened a PR.
  - A run with no PR ends the line at the commit count.

### Finalize - the step order inside §8.4

Before finalizing, including on resume, check for harness edits since the last PASS. Repeat §5.1's checks and fresh review of the entire changed task with updated evidence. Halt at §5.5 without a current PASS.

When quality-gate ran, require `.quality_gate.publication_gate` to be `clear` before any Finalize step, including on resume. If held or missing, halt at §5.5 before splitting branches, re-pushing, or opening the PR.

1. **Split forced refactors off the feature PR - only when `pr.wanted: true`.** Follow [`forced-refactor-split.md`](references/forced-refactor-split.md), which also says why it runs first.

   A milestone split exits 2 before moving commits. Pause publication and allocate a unique PR number in the index before splitting manually. After any split, update both breakdown diagrams and revalidate the plan before publishing.

2. **Re-push gate fixes.** If `git rev-list --count '@{u}..HEAD'` is positive, push again with the same explicit refspec.

   - A push failure halts at §5.5. The `by-hand` route skips the push per §8.1.

3. For a requested PR, [rate the branch and reconcile after-deploy rows](references/batch-end-pr.md#rate-the-tier-first) first.

   [Run any outstanding agreed checks](#run-the-agreed-checks) for final HEAD. Write and check the [delivery report](#write-the-delivery-report) even without a PR or gate commits.

   For a requested PR, if scoring, recapture or cleanup changes the proof, [reconcile the after-deploy rows again](references/batch-end-pr.md#prepare-pr-evidence-before-the-report). Update and recheck the report before opening the PR.

4. **Open a draft only with authority and `pr.wanted: true`.** Verify the target and head before [PR creation](references/batch-end-pr.md). On resume reuse only a matching draft.
   - For `stack.wanted: true`, [publish each admitted layer](references/stacked-by-task-batch-end.md). For other PR labels require a new [draft handoff](references/scheduling.md#publish-and-reconcile) before creation and confirm the result with the scheduler.

   - **Any failure there is a §5.5 halt**, per that file's own closing rule.
   - For `pr.wanted: false`, report no PR in the package and continue.

5. **Check the authored PR evidence when step 4 opened a PR.** Confirm the shared evidence section in the description reflects the final snapshot.

6. **Print the package**, closing with the review notification. On the last unit, finish any [eligible watch](references/watch-after-push.md) before step 7.

   For each accepted PR, have [swarm](../swarm/SKILL.md) confirm all its workers and subprocesses stopped. Verify the retained local branch and live published remote branch both point to the accepted tip. Use [git-worktrees](../git-worktrees/SKILL.md) to clean up eligible PR checkouts independently. Never delete a PR branch.

7. **Finalize the phase.**
   - With [queued layers](references/stacked-by-task-batch-end.md#where-the-branch-gets-recorded), preserve the state and stop here.
   - Set `phase: "presented"`, then dispose of the state file with `trash <state-file>`, never `rm`.
   - `check-file-removal-recoverability.py` blocks `rm` because Git cannot recover the file in `/tmp`.
   - When removing the last state file, also run `trash /tmp/implement_<session_id>.expected` if present. Leaving that marker blocks Stop.
   - The Stop hook releases at this phase. Never resume a presented batch.
   - **Write `presented` only here.**
   - An earlier write could let the run stop after §8.1's push without running the gates.

## Supporting tools

- Check [task readiness](scripts/check-pr-dependencies-ready.py), [branch selection](scripts/need-git-checkout.py) and [branch names](scripts/get-pr-branch-name.py) before checkout.
- Use [task ordering](scripts/resolve-task-order.py) for stacks and [loop state](scripts/implement-loop-state.py) to advance or halt execution.
- At batch end, check the [push route](scripts/get-push-route.py), [plan IDs](scripts/check-plan-id-leaks.py) and [delivery report](scripts/check-delivery-report.py).
- For feature PRs, see [forced refactors](scripts/split-forced-refactors.py).
- For maintenance, see [tests](scripts/tests/) and [type checking settings](scripts/pyrightconfig.json).

## Historical experiment

For the comparison of TDD approaches, see the [pilot report](assets/experiment_top-down-vs-bottom-up-pilot.md) and [evaluation protocol](references/top-down-ab-eval.md). Skip both during implementation.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) illustrates this workflow for humans. Don't load it. The steps above take precedence. Regenerate the diagram whenever the flow changes.
