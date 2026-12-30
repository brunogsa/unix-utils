---
name: implement
description: "Execute approved plans end-to-end using the session tasklist. Trigger: /implement [id(s)] or natural language (\"let's implement that\", \"implement this plan\") for a plan file or a plan approved in chat."
words-budget: 8192
---

## Usage

```
/implement <task-ids> | <PR-label(s)> [--auto] [--stacked-by-task] [--watch | --no-watch] [--watch-auto-solve | --no-watch-auto-solve]
```

Use [after-deploy resume](references/after-deploy-resume.md) on “merged”, “deployed” or `watch-pr` deployment handoff.

Select unique task prefixes (`1, 2`) or PR Breakdown labels (`PR-1, PR-2`). `--auto` uses answers or defaults (§1.2).

`validate-delivery-report <arguments>` runs only `scripts/check-delivery-report.py` with those arguments. Return diagnostics and exit status.

Write `delivery-report_<slug>.md` in CWD only after completion or explicit request. Report routine checks in chat.

## Execution model

The root owns setup, tasklist, worktrees, acceptance, approvals, commit verification and review handoff. Serialize queue changes, plan edits, branch records, checkpoints, integration and publication. Dispatch asynchronously. Use configured reviewer models and a stronger root than Sonnet coders.

Keep one owner per PR and one per task through repairs and retries. Workers edit only their assignments. [Check progress](references/supervision.md#check-progress) at checkpoints, handoffs and before expensive attempts. Supply plan, optional spec and history base. Verify shared tooling before dependent work.

### Schedule the selected units

Run §1-2 once, §3-8 per unit (PR label or task list). Only [merge mode](references/pr-awareness.md) allows concurrent PRs. Native stacks stay sequential. For `stack.wanted` use [sequential layers](references/stacked-by-task.md#stacked-mode-is-strictly-sequential), never `coordinate`.

After setup, authorized resume, completions and capacity changes, reconsider PRs and tasks together in plan order. Start even one ready assignment immediately.

- Intersect permissions and prerequisites with [loop state](scripts/implement-loop-state.py) `--eligible-set <state-file>` per unit.
  - For labels with `stack.wanted: false`, dispatch only new assignments from [schedule-ready-work.py](scripts/schedule-ready-work.py) [`coordinate`](references/scheduling.md).

- Have [swarm](../swarm/SKILL.md) check disjoint ownership, paths, callers and outputs against active work. Serialize conflicts. Hold unknowns.
- Check [headroom](../../scripts/check-machine-headroom.py) during ramp-up, capacity changes, dispatch and immediately before [heavy work](references/scheduling.md#run-heavy-commands).
  - Check client slots, disk and each task’s [resource estimate](../../formats/plan/references/plan-task-details-and-decisions.md#task-fields). Follow the [worker limits](references/scheduling.md).
  - Count each CPU slot once. Run cheap checks first.
  - If a task outgrows its estimate, stop starting heavy work. At the next safe checkpoint, keep edits, release idle resources and requeue with a revised estimate.
- Queue insufficient or unknown capacity without penalty. Preserve workers and results. Retry with bounded delays and attempts even without completions. Report holds.

Load `proof-standards`. Consult [proof-review](../proof-review/SKILL.md) before checks and retries. Record access, outage and decision blockers. Retry per §5.2. Report persistent failures.

## 1. Pre-flight (orchestrator)

Create tasklist entries before each slow §1.4-1.6 step (worktree, dependency install/build, baseline). Mark `in_progress` on start and `completed` on finish.

### 1.1. Locate the plan (and spec)

Record chat-approved tasks via [tasklist](../tasklist/SKILL.md). [Dispatch](../dispatch-and-verify-agent/SKILL.md) in dependency order ([swarm](../swarm/SKILL.md) for groups). Preserve scope and verification. Report results.

Use explicit paths or search CWD for `plan_*.md` and optional `spec_*.md`.

Print paths matched by `<slug>`. Resolve missing or ambiguous plans per §1.2.

Load [test standards](../test-standards/SKILL.md) before each task. Record deviations and sync plan and tasklist via [status markers](../task-status-markers/SKILL.md).

Only §3.4 assigns the PR issue to the user and sets In Progress automatically. Leave other writes to `plan-to-issue-tracker`. Skip tracker comparison.

### 1.2. Pre-flight defaults, stated - never asked

State prior choices and defaults together before dispatch. Record for §2.3. Neither defaults nor `--auto` authorize publication.

- Isolate each assignment (§1.4). Include only explicitly authorized secrets.
- Default to one PR per unit after gates unless CLAUDE.md requires direct default-branch commits. Verify push and draft authority separately. Resolve ticket silently via [create-pr](../create-pr/SKILL.md). Announce omissions.
- Stack tasks only by request, subject to [both vetoes](references/stacked-by-task.md). Warn above four open PRs per chain. Queue the fifth until a layer lands and the base verifies.
- §8.2 defaults to `/quality-gate` with [authorized fixes](references/batch-end-review.md). Pass `--auto`. With auto-fix off add `--report-only` allowing only authorized missing planned tests.
- Enable §1.6 and §8.3 together per PR independently of §8.2 unless declined or [local policy](../test-standards/SKILL.md) forbids full runs. When ineligible, run focused tests locally and use full PR CI where available.
- Watch CI and auto-solve threads by default, even under `--auto` or disabled gate repairs. `--watch` or `--no-watch` controls watching.
  - Apply `--watch-auto-solve` or `--no-watch-auto-solve` only when watching.
  - Exclude `pr.wanted: false` even with CI. With watching off, `by-hand` or no eligible PR, skip watch and CI block.
  - Otherwise follow [watch procedure](references/watch-after-push.md) after final push and package or after halt for opened PRs.
- Resolve default base via `~/unix-utils/configs/agents-cli/scripts/resolve-base-ref.py`. Validate explicit literal via `git check-ref-format "refs/heads/<branch>"`.
  - Try `refs/heads/<branch>` then `refs/remotes/origin/<branch>`. Stop if neither exists. Save exact ref and literal.

[Ask](../interview-for-decisions/SKILL.md) via [client tools](../personal-environment/SKILL.md) only for multiple plans (number matches, `plan pick`) or none (`plan path`, mention `to-plan`). Record answers. Under `--auto` skip questions. Stop before dispatch naming unresolved decisions.

### 1.3. Validate dependencies

For a `Milestone:` plan, verify `Entry requirements` against the collection's local index, even for a single task. Stop if either is missing. Hold each affected item until its outside dependencies are satisfied.

Validate before §2 and after any plan rebuild or graph change, once per revision.

```bash
~/unix-utils/configs/agents-cli/scripts/read-plan-tasks.py validate <plan-file>
```

Check task and PR graphs and projected dependencies. PR checks pass without PR Breakdown or with "Single PR." On failure stop, report stderr and fix before retrying.

### 1.4. Prepare isolated worktrees

Use [git-worktrees](../git-worktrees/SKILL.md) even for one assignment. Reserve each new PR, first task and peak helpers together or queue all. Pass reserved slots to helpers. Require separate clean branches and indexes on verified bases. Never touch unowned changes or fall back to the main checkout. [Provision caller checkouts](references/worktree-setup.md) only on request.

### 1.5. PR labels

Resolve every label to task IDs via [`references/pr-awareness.md`](references/pr-awareness.md) before §2.

### 1.6. Full-suite baseline

When enabled, follow [baseline capture and result handling](references/full-suite-baseline.md).

## 2. Seed the tasklist once before dispatch

For each unit list tasks in order, then reminders.

### 2.1. One entry per task

Keep each ID `pending` until dispatch. Prefix labeled subjects like `PR-2 · 5. <task title>`. Track only status. Store attempts, gate results and repair SHAs in §2.3 JSON.

### 2.2. Batch-end reminders

Append one `[Reminder]` per enabled step. Record skips only at §8.4.

```
§8.1 Push and record branch
§8.1 Check plan IDs immediately afterward
§8.2 Quality gate if quality_gate.wanted
§8.3 Repo-green if repo_green_gate.wanted
§8.4 Re-push, open PR, package
```

Number `Batch-end <i>/<N>`, prefixing labeled entries `PR-N ·`. Omit run values. Mark `in_progress` then `completed`. Skip push only for `by-hand`.

### 2.3. Write the state files and notes.md - now, then keep them current

Immediately create `<scratchpad>/notes.md` for §5.5 per [scratchpad](../scratchpad/SKILL.md) and private JSON per unit (always `0600`).

  - `/tmp/implement_<session_id>.json` for plain tasks.
  - `/tmp/implement_<session_id>_pr<n>.json` for every label now.

#### State file schema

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
  "review_gate_dispatches": 0,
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

- Share initial `start_sha` (`git rev-parse HEAD`). Leave `batch_base_sha` empty until §3.2.
- Copy §1.2 settings including `worktree`, `pr`, `quality_gate.wanted` and `repo_green_gate.wanted`. `base.ref` holds exact ref, `base.branch_override` literal override or `null`. Recover missing `base` from original pre-flight on resume.
- Set `quality_gate.auto_fix`, `watch.wanted` and `watch.auto_solve` per §1.2 (default true). Read each child flag only if `wanted`.
- Create one `tasks[]` row per ID. Record each private branch, task ID and checkout path in the worker roster. Set `worktree_path` for private tasks only.
  - With `stack.wanted`, `tasks[].branch` always names the public layer, including at enrollment.
  - Otherwise `tasks[].branch` names the private task branch and `worktree.branch` the publication branch.
- Call `task-dependencies PLAN` via [read-plan-tasks](../read-plan-tasks/SKILL.md) once per validated plan. Stop on parser failure. Require one row per selected task.
  - Convert `Task N<TAB>Task A,Task B` to `depends_on` now, keeping every ID (`["3", "5"]` or `[]`). Scheduler checks internal IDs, §3.1 checks external IDs.

- [Record order or refusal](references/multi-pr-options.md#stack-state). For stacks [declare layers](references/stacked-by-task.md#stacked-mode-is-strictly-sequential) before enrollment. Require every unit ID exactly once and no others in `stack.order`.
- `pr_label` is `""` or `PR-N`. For requested labeled PRs, [verify parents before enrollment](references/pr-branch-creation.md#verify-every-parent). Set `publication_plan` to the validated private copy's absolute path.
- Use `task`, `n`, `result`, `signature` and `at` for ordinary `attempts[]`. The [review writer](references/task-review.md#save-a-task-review) records review attempts.
  - Reuse interrupted state across restarts with `review_assignment`, `head` and `review_history`. Revalidate before dispatch, advancement and gates.
- Copy §1.6 log path, failures and exact Suite inventory to `baseline.log_path`, `baseline.failures` and `baseline.inventory` respectively. Leave empty if disabled.

Persist both artifacts after every change. For interrupted `watching`, [report interruption](references/watch-after-push.md), set `presented` and stop.

Supervise each unit before dispatch and on resume. Preserve pending work across compaction. Record intent before acting. On authorized resume reconcile workers, worktrees, refs and remote state. Reuse verified results once.

Only installation operators may [enable recovery](references/supervision.md#installation-handoff), initially disabled. Workers cannot approve their revision. Missing or stale approval blocks automatic recovery and supervised PR writes. Report why and continue authorized independent work.

For new `pr.wanted: true` units initialize [before checkout or dispatch](references/supervision.md#supervise-a-run) at §2.3. With verified ownership [checkpoint every effect](references/supervision.md#supervise-a-run), including standalone runs.

On startup or resume without a trusted owner, report verified progress and pending PR work for the matching session, client and checkout. Include the unit label, recoveries and evidence. Keep warnings until the user sees them. A reporting match grants no dispatch, retry or continuation.

Standalone runs recheck authority and ownership at dispatch. Normal Stop permits one continuation request per verified step. Check the effect before allowing one same-operation retry for a verified temporary failure. Compaction and worker changes never renew attempts.

Claude Code and Codex hooks lack ownership and wait evidence. [Live checks](../../lib/supervision/live.py) block automatic continuation and retries. Report the gap. Leave active goals to the client and never type into a terminal on a delay.

Respect pauses, policy stops, permissions, pending questions and work already in progress. If evidence or a reply channel is missing, report the reason and hold the affected operation. Continue independent authorized work.

## 3. Start each unit once before first dispatch

### 3.1. Check out this unit's branch - once, here, by the orchestrator

Before checkout or dispatch, including on resume, check this unit's comma-separated task IDs against a [fresh public plan copy](../read-plan-tasks/SKILL.md).

```bash
~/.claude/skills/implement/scripts/check-pr-dependencies-ready.py --tasks <plan-file> <task-ids>
```

Require `[Done]` for external clarify tasks, PR gates and other prerequisites. Hold affected units on failure. Plain IDs integrate into the verified current branch.

For labels ask once. Under `--auto` follow the script.

```bash
~/.claude/skills/implement/scripts/need-git-checkout.py <plan-file> <PR-N>
```

For either answer only the root prepares the [destination](references/pr-awareness.md#branch-selection). Use [PR branch naming](references/pr-branch-creation.md) for new names. Preserve checkouts and refs on uncertainty.

### 3.2. Capture `BATCH_BASE_SHA`

Record pre-edit HEAD as `BATCH_BASE_SHA` in `batch_base_sha`. Verify and retain on resume. Recap `git log <base-branch>..HEAD` in 3-5 lines from messages. Check diffs only for missing rationale. Omit raw log.

### 3.3. Match this unit's task-ids

Match numeric prefixes exactly. Stop and report duplicate headings as plan drift.

### 3.4. Activate a task

Without a spec, workers track substeps. Log your own on the live tasklist too. Before each launch recheck [readiness](#schedule-the-selected-units) and record `in_progress`, branch and checkout path per §2.3. Pass that checkout to every child. Activate once.

- Use `tasklist_update` to mark the task `in_progress` with substeps in breadcrumb (e.g. acceptance titles).
- **Claim its tracker issue** per [`references/issue-start.md`](references/issue-start.md). Continue even if the tracker fails.
  - Only when the plan's tracker passes that file's access gate.
  - Only when the task's `### PR-N.` entry has a non-empty `**Issue**:` field, or a legacy `**Linear**:` field until 2027-03-19, with no outcome recorded in `notes.md` yet.

For TDD the root logs attempts with current and previous labels. Use [TDD dispatch](../test-driven-development/SKILL.md) for rejected RED. [The GREEN coder](../../agents/tdd-green-coder.md) keeps one checklist per label. `direct-coder.md` skips both cycle and checklist.

### 3.5. Mid-flight sub-steps

Record any new behavior and its planned check before implementation. A helper that only supports an existing case needs no separate cycle. Report deviations under §4.4.

## 4. Dispatch the task subagent

### 4.0. Pick the lane, per task

Before dispatch run `/read-plan-tasks planned-tests <plan-path> <task-N>`. Check every eligible ID. Exit 1 stops (§1.3). Empty stdout assigns [`direct-coder`](references/direct-coder-dispatch.md) direct edits.

Nonempty stdout or transfer to TDD assigns one `general-purpose` owner solely to [coordination](../test-driven-development/SKILL.md) (§4.1). Pass task ID, checkout, all planned cases and reserved slots.

Allow only `direct-coder`, `tdd-test-writer`, `tdd-red-verifier` and `tdd-green-coder` as assigned. Relay each specialist's report to the root.

[Check every launch](../dispatch-and-verify-agent/SKILL.md), including TDD, retries and reviews. Hold affected work on failure. [Swarm](../swarm/SKILL.md) coordinates groups and pauses.

Honor specialist pins. Use Sonnet or equivalent for unpinned owners. Allow 30 minutes per launch (Claude Code background `Monitor`, `timeout_ms: 1800000`). On expiry request subtree stop. Record `timeout` as failure (§5.2).

Both coders run `measure-quality-metrics.py --per-unit`. Prepare before first dispatch and relay `ask` records.

#### 1. Coder metrics tool map

The root reads and prepares the map once per run. Coders cannot dispatch the inspector. Follow [measure-code-changes](../../internal-skills/measure-code-changes/SKILL.md) for inspector verification and detector changes. Dispatch inspector only if `/tmp/quality-metrics_<session id>.json` lacks repo/base.

Use directory name above main session's `scratchpad` for `session_id`, `<SESSION_ID>` and both lanes' Optional `session-id: <your own session id>` on every coder dispatch.

#### 2. Asks

Coders report each tooling failure via `ask` without prompting. [Repair automatically unless user explicitly requests `defer`](references/metrics-recovery.md). Never redispatch on `ask`.

#### 3. Claimed exceptions

Include each [claimed exception](references/metrics-recovery.md#3-claimed-exceptions) in §8.2.

Both coders run `comment-gatekeeper` before committing any comment. See [`references/comment-gate.md`](references/comment-gate.md) for acceptance rules.

`tdd-green-coder.md` and `direct-coder.md` define each lane's workflow. Supply only task data below in the prompt.

### 4.1. Context contract - tdd-green-coder lane

For a TDD dispatch, follow [the TDD inputs](references/tdd-dispatch-inputs.md).

### 4.2. Mid-execution design forks - the subagent never spawns a reviewer

`tdd-green-coder.md` resolves open forks. Report soft forks as Deviation and hard forks as `blocked` (§4.4).

### 4.3. Routing mid-execution discoveries

`tdd-green-coder.md` defines Drift (fix), abstract-in-place (express in code) and Scout (report only). `direct-coder.md` uses Drift and Scout only.

Route **only Scouts and Deviations** by kind per [`references/unplanned-addition-routing.md`](references/unplanned-addition-routing.md).

The gate converts in-scope Scouts to findings with `**Scout task**: #<id>` and deletes those tasks. Leave others for human review.

### 4.4. Report back

[Preserve manual proof and RED](#delivery-evidence) before redispatch or cleanup.

Use agent report fields (§4.0).

- **Commits** contains SHAs (§5.1).
- **Scouts** lists items (§4.3).
- For `blocked` only, **Blocked on** names clearance conditions (§5.2).

At acceptance log elapsed time, specialist turns, test/review/repair times, cases, defects and missing measurements in session notes. Separate concurrent intervals from elapsed.

#### Delivery evidence

Keep proof at delivery root across sessions.

##### Preserve returned manual evidence

On manual returns, [preserve reports and links](references/returned-proof.md#preserve-returned-manual-evidence) immediately.

##### Preserve RED on return

Immediately [capture RED](references/returned-proof.md#preserve-red-on-return) on every `tdd-green-coder` return including retries, transfers, parallel tasks and batch-end fixes.

##### Run the agreed checks

Attempt all agreed pre-merge checks. Run affected services/infrastructure locally against production-like remotes or mocks. Apply [proof standards](../proof-standards/SKILL.md) before production variables.

When a capability blocks checks, [file a task before fallback](references/returned-proof.md#when-a-capability-is-missing).

##### Store captures

Stamp capture checkout before cleanup with first seven hex digits from `git rev-parse --short=7 HEAD`. Append `-dirty` on nonempty `git status --porcelain --untracked-files=no`.

Keep `proofs/<slug>/<commit7>[-dirty]-<what>-<session8>.<ext>` untracked in delivery checkout throughout. Use first eight characters of writing session ID and distinct filesystem-safe names per attempt and proof, including parallel copies.

Mask tokens, authorization/cookie headers, secrets and PII in memory or stream. Inspect before writing any bytes. Preserve commands, exit codes and test names.

##### Write the delivery report

At §8.4 write untracked [delivery report](../../formats/delivery-report.md) at delivery root per PR (unique slug, final HEAD). Send runnable items and proof to `proof-review`. Copy independent Actual Evidence Scores. Leave merge/deployment checks pending until runnable.

From delivery checkout run `python3 <implement-skill-dir>/scripts/check-delivery-report.py delivery-report_<slug>.md`.

For RED, stale proof or unavailable reruns, [recheck or document the gap](references/returned-proof.md#red-stale-or-missing-links). Resolve or record other findings before publishing.

Clean only this run's verification processes and worktrees, keeping report and `proofs/`. Recheck and [replace dead links](references/returned-proof.md#red-stale-or-missing-links).

## 5. Accept, retry & advance (orchestrator)

### 5.1. Verify commits and harness changes

Integrate in task order within each PR. Never merge sibling PRs. After [swarm](../swarm/SKILL.md) confirms writers stopped, rebase private branches onto their own destination before final checks and fresh review. For coordinated labels use [finish and prepare](references/scheduling.md#dispatch-and-integrate). Preserve conflicts and hold integration.

[Verify results and evidence](../dispatch-and-verify-agent/SKILL.md). Hold missing or failed checks. Resolve each **Commits** SHA (§4.4).

```bash
git cat-file -e <sha>^{commit}
```

Exit 0 confirms existence. Compare artifact or diff with assignment. Missing or unresolved commits, blocks and timeouts require §5.2.

[Save harness reviews](references/task-review.md#save-a-task-review). Use [Coordinate a review](../dispatch-and-verify-agent/SKILL.md) with fresh `harness-reviewer` covering the entire task, prior evidence and findings.

Require current PASS before acceptance or worktree merge. Resume unfinished reviews (§5.2). On recheck or post-PASS edits [verify the approved artifact](references/task-review.md#after-approval).

Record reviewed tip and integration base. Under exclusive control recheck both and §8 prerequisites. Fast-forward only to that reviewed commit, using [integrate](references/scheduling.md#dispatch-and-integrate) for coordinated labels. If either tip moves, invalidate acceptance, reconcile, repeat checks and obtain fresh review. Verify containment before §5.4. After preserving proof release each inactive eligible task checkout via [git-worktrees](../git-worktrees/SKILL.md).

### 5.2. On failure or a block

Follow [failure and halt](references/failure-and-halt.md) for ordinary attempts, review holds and retries. Obey `implement-loop-state.py` on both clients.

### 5.3. On `stuck`

Mark terminal and plan `[Blocked]`. Block transitive dependents. Apply §5.5 to that PR.

### 5.4. On an accepted `done` - advance

Count the saved review pass once. Otherwise record `result: "pass"`, `signature: "n/a"`. A bare pass cannot close prior findings.

After full acceptance set `status: "done"` and `reason: "done"`. Mark plan `[Done]` (§6), file Scouts (§4.3) and mark `completed` via `tasklist_update`.

Run [implement-loop-state.py](scripts/implement-loop-state.py) with `<state-file>`. Resolve review holds via §5.2 before advancing the affected task or its dependents.

- `reconcile-task`. For passes still `in_progress`, [reconcile without recounting](references/failure-and-halt.md#reconcile-a-recorded-pass).
- `next-task`. [Recheck readiness](#schedule-the-selected-units) and repeat §3.4 for admitted tasks. For stacks dispatch only the next eligible `stack.order` ID.
- `wait`. Recheck other units, resume unfinished reviews (§5.2), rerun after sibling delivery.
- `gates`. Recheck approvals and reconcile legacy history (§5.2). Once all `done`, set `phase: "gates"` and enter §8.
- `halted` (all terminal or dependency deadlock) or `halt-budget` (dispatch budget exhausted) requires §5.5.

**Only the script decides `wait`, `halted` or `gates`.**

### 5.5. Hold affected work

Follow [failure and halt](references/failure-and-halt.md). Hold the affected PR and descendants. Continue independent merge-mode units. On pause, shared risk or uncertain impact stop all dispatch, integration, publication and cleanup until authorized recovery. Have [swarm](../swarm/SKILL.md) account for nested workers and subprocesses. Preserve edits, refs and checkouts.

## 6. Status markers

Only the orchestrator edits markers after loading [`task-status-markers`](../task-status-markers/SKILL.md).

After the final verified §8.1 push manually prefix the PR heading with `[Done]` per [the branch record](references/batch-end-pr-branch-record.md). For stacks write each `**Branch**:` per [`references/stacked-by-task-batch-end.md`](references/stacked-by-task-batch-end.md#where-the-branch-gets-recorded).

## 7. Commit model

Subagents commit at least once per task. For TDD, `tdd-red-verifier` commits planned tests or approves a [temporary regression check](../test-driven-development/SKILL.md). `tdd-green-coder` verifies and commits GREEN. Commit refactors separately per `commit-standards`.

`direct-coder.md` commits once per logical change. Send Scouts uncommitted to root.

Leave `/refactor-check`, `/compare-plan-and-tests` and `/quality-gate` to the user or §8.2. Never invoke automatically mid-task.

## 8. Batch end

Reread §8 on entry after compaction.

Enter only on §5.4 `gates`. Keep `phase` at `gates` through checks. A push cannot complete delivery or authorize continuation.

Only the root publishes. Before integration and each remote action reverify authority, prerequisites, assigned branch, pushed tips, draft base, parents and independent review of the exact tip. Hold descendants of changed parents pending revalidation. Record intent, read back results and reconcile interruptions before retrying.

Run §8.1-8.4 in order over `<BATCH_BASE_SHA>..HEAD` for asynchronous review. For [pending publication](references/failure-and-halt.md#pending-publication) defer only GitHub steps.

### Push & branch record (§8.1)

1. When authorized, push from the assigned checkout even without PR via [commit-standards](../commit-standards/SKILL.md) with `-u` and literal `git branch --show-current` output. [Stacks replace this step](references/stacked-by-task-batch-end.md).
   - If `~/.claude/skills/implement/scripts/get-push-route.py` prints `by-hand` (main/master), skip all §8 pushes. Package `git rev-list --count @{u}..HEAD` (`<BATCH_BASE_SHA>..HEAD` if `@{u}` fails) and `git push -u origin HEAD`.

   - On push failure, [check what can still proceed](references/failure-and-halt.md#pending-publication) before applying §5.5.

1a. Immediately run `~/.claude/skills/implement/scripts/check-plan-id-leaks.py --base <BATCH_BASE_SHA>`. Commit and re-push fixes until exit 0 before either gate. Queue pushes awaiting GitHub.

  - Avoid `UTAC-<n>`, `DTAC-<n>` and `T<n>` from uncommitted plans. Link committed criteria.

2. [Record labeled branches](references/batch-end-pr-branch-record.md) per §6. Halt (§5.5) on failure.

### Optional gates (§8.2 and §8.3)

Follow [enabled gates](references/batch-end-review.md) per PR, bottom-up.

- §8.2 runs `/quality-gate` with PR task IDs and §1.2 auto-fix flag. Only its `compare-plan-and-tests` checks planned tests at final state and writes missing tests. The human handles outstanding findings via `/address-verdicts`.

- If §8.2 is disabled, continue to §8.3. Include "hard metrics not run (quality gate skipped by request)" verbatim in the package. A later run requires a manual `/quality-gate` invocation.

- §8.3 classifies final lint and test results against baseline.
  - If disabled, continue to §8.4. Report no repo-green pass, the policy or developer opt-out and every planned full-suite or repo-wide command §4.1 dropped.

### The review package (§8.4)

Require all tasks `[Done]` or halt (§5.5).

- **Delivery report** linking changelog and verified proofs. List all tasks as `done` with commit SHAs.
- [Results for enabled gates](references/gate-outcomes.md).
- For pre-existing issues [report all Scout decisions](references/gate-outcomes.md#scout-notes).
- Print `git diff BATCH_BASE_SHA..HEAD` with SHA substituted.
- List retained worktrees with paths, branches and reasons.
- Only for tracker outcomes logged in `notes.md` include each URL and outcome per [`issue-start.md`](references/issue-start.md) Reporting.

### Degraded

Collect opt-in failures from workers. Under **Degraded** report module, task and user fallback per failure or `N/A - no module was in play`.

### Closing review notification

Print last, without findings or counts except commits.

- **Review starts at `<BATCH_BASE_SHA>`**. Show each unit’s verified pre-edit short SHA and subject.
- Give PR label or `this batch`, pushed branch, `git rev-list --count <BATCH_BASE_SHA>..HEAD` and URL only if opened.

```
PR-2 - branch `feat/parser/pr2` - 4 commits to review - https://github.com/<owner>/<repo>/pull/17
```

### Finalize - the step order inside §8.4

Before Finalize and on resume [revalidate approval](references/task-review.md#after-approval) for complete affected harness diffs with current proof. Halt (§5.5) without current PASS.

Before each Finalize step and on resume, verify [each PR's scope](references/batch-end-review.md#gate-each-pr), approvals and enabled gates. Require `.quality_gate.publication_gate` to be `clear` for enabled §8.2. For enabled §8.3 require `GREEN` or [draft-only clearance](../quality-gate/SKILL.md) for `GREEN-WITH-EXCEPTIONS`. Halt (§5.5) on gaps.

After clearance set `phase: "tails"` before step 1 even with both disabled.

1. Only for `pr.wanted: true` follow [`forced-refactor-split.md`](references/forced-refactor-split.md) first.
   - A milestone split exits 2 before moving commits. Pause publication and allocate a unique PR number in the index before splitting manually.
   - After splitting, update both diagrams, revalidate the plan and [gate both branches](references/batch-end-review.md#gate-each-pr) before publication. Resume at step 2.

2. [Reconcile all gated targets](references/forced-refactor-split.md#reconcile-final-targets) bottom-up, respecting publication holds and §8.1 skips.

3. Requested PRs first [rate the branch and reconcile after-deploy rows](references/batch-end-pr.md#rate-the-tier-first).
   - Always [run outstanding agreed checks](#run-the-agreed-checks) for final HEAD and write and check [delivery report](#write-the-delivery-report) even without PR or gate commits.

   For a requested PR, if scoring, recapture or cleanup changes the proof, [reconcile the after-deploy rows again](references/batch-end-pr.md#prepare-pr-evidence-before-the-report). Update and recheck the report before opening the PR.

4. Only for `pr.wanted: true` follow [`batch-end-pr.md`](references/batch-end-pr.md) including failure handling and **"Unexpected extras"** for gate commits. Otherwise report no PR and continue.
   - Draft once per gated target bottom-up from final diff and evidence. Reuse only verified matches. Never refresh.
   - For stacks [publish admitted layers](references/stacked-by-task-batch-end.md).
   - For coordinated labels require a fresh [handoff](references/scheduling.md#publish-and-reconcile) before creation and confirm afterward.

5. If opened, verify shared PR proof against final snapshot.

6. Print package ending with review notification. After final package for [eligible watches](references/watch-after-push.md), set `phase` to `watching` and nest `watch-pr`. Finish CI outcome block before step 7.

   Have swarm confirm all workers and subprocesses stopped. Verify local and live remote tips match the accepted commit. Release eligible PR checkouts independently via [git-worktrees](../git-worktrees/SKILL.md). Retain PR branches.

7. Preserve state for [queued layers](references/stacked-by-task-batch-end.md#where-the-branch-gets-recorded). Otherwise only here set `phase: "presented"`, then `trash <state-file>`, never `rm`.
   - With last file also run `trash /tmp/implement_<session_id>.expected` if present. Never resume presented batches.

## Supporting tools

- Check [task readiness](scripts/check-pr-dependencies-ready.py), [branch selection](scripts/need-git-checkout.py) and [branch names](scripts/get-pr-branch-name.py) before checkout.
- Use [task ordering](scripts/resolve-task-order.py) for stacks and [loop state](scripts/implement-loop-state.py) to advance or halt execution.
- At batch end, check the [push route](scripts/get-push-route.py), [plan IDs](scripts/check-plan-id-leaks.py) and [delivery report](scripts/check-delivery-report.py).
- See [forced refactors](scripts/split-forced-refactors.py) for feature PRs and [tests](scripts/tests/) and [type checking settings](scripts/pyrightconfig.json) for maintenance.

## Historical experiment

For TDD comparisons only see [pilot](assets/experiment_top-down-vs-bottom-up-pilot.md) and [protocol](references/top-down-ab-eval.md).

## Flowchart (human-facing)

Skip the human [diagram](assets/flowchart.md) during execution. These steps govern. Update it whenever the workflow changes.
