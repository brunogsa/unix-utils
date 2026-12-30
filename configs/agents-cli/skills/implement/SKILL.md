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

`--auto` uses answers or defaults (§1.2), stopping to name missing decisions.

Select unique task prefixes (`1, 2`) or PR Breakdown labels (`PR-1, PR-2`).

`validate-delivery-report <arguments>` runs only `scripts/check-delivery-report.py` with those arguments. Return diagnostics and exit status.

Write `delivery-report_<slug>.md` in CWD only after completion or explicit request. Report routine checks in chat.

## Execution model

The root owns setup, tasklist, state, worktrees, acceptance, integration, approvals, publication, commit verification and review handoff. Dispatch asynchronously. Use configured reviewer models and a stronger root than Sonnet coders.

Keep one owner through repairs and retries. [Check progress](references/supervision.md#check-progress) at checkpoints, handoffs and before expensive attempts. Supply plan, optional spec and history base. Verify shared tooling before dependent work. Parallelize eligible file-disjoint tasks (§5.4).

### Two delivery shapes, chosen at §1.2 - never by the plan

Default to one PR per unit (`PR-N` or all `<task-ids>` without PR Breakdown). Explicit stacks use sequential task PRs.

### Repeat the batch flow per PR

For PR labels like `/implement PR-1, PR-2`, use [`references/pr-awareness.md`](references/pr-awareness.md) for order, stops, branches and per-PR gates and diff scope. Run §1-2 once, then §3-8 per PR in order.

### Chain-abort, with no human gate

Before checks and retries, consult [proof-review](../proof-review/SKILL.md). Record human blockers (access, upstream outages, decisions). Never guess. Finish independent tasks (§5.5). Retry failed verification per §5.2 and report persistent failures.

## Skills to load

- `proof-standards`

## 1. Pre-flight (orchestrator)

Keep §1.2's worktree for the human. `git-worktrees` manages the worktrees it creates.

Create tasklist entries before each slow §1.4-1.6 step (worktree, dependency install/build, baseline). Mark `in_progress` on start and `completed` on finish.

### 1.1. Locate the plan (and spec)

Record chat-approved tasks via [tasklist](../tasklist/SKILL.md). [Dispatch](../dispatch-and-verify-agent/SKILL.md) in dependency order ([swarm](../swarm/SKILL.md) for groups). Preserve scope and verification. Report results.

Use an explicit plan path or search only the working directory.

```bash
ls -1 plan_*.md spec_*.md 2>/dev/null
```

Use one pair and print both paths. Match by `<slug>`. Defer ambiguity or absence to §1.2. Proceed with plan alone when spec is absent.

Load [test standards](../test-standards/SKILL.md) before each task. Record deviations and sync plan and tasklist via [status markers](../task-status-markers/SKILL.md).

Only §3.4 assigns the PR issue to the user and sets In Progress automatically. Leave other writes to `plan-to-issue-tracker`. Skip tracker comparison.

### 1.2. Pre-flight defaults, stated - never asked

Honor prior choices. State all settings together before dispatch and record for §2.3. Copy needed `.env` from original checkout without asking.

- Create worktrees only on request from HEAD with symlinks (§1.4).
- Open a PR after gates by default unless CLAUDE.md requires direct default-branch commits. This affects opening only. Resolve ticket silently via [create-pr](../create-pr/SKILL.md). On failure omit ID and announce omission.

- Stack only by request, subject to [order and both vetoes](references/stacked-by-task.md).
- Above 4 PRs (tasks if stacked), [warn and recommend a smaller batch](references/multi-pr-options.md), even under `--auto`. Continue unless narrowed.
- §8.2 defaults to `/quality-gate` with [authorized fixes](references/batch-end-review.md). Pass `--auto`. With auto-fix off add `--report-only` allowing only authorized missing planned tests.

- Enable §1.6 and §8.3 together per PR independently of §8.2 unless declined or [local policy](../test-standards/SKILL.md) forbids full runs. When ineligible, run focused tests locally and use full PR CI where available.

- Watch CI and auto-solve threads by default, even under `--auto` or disabled gate repairs. `--watch` or `--no-watch` controls watching.
  - Apply `--watch-auto-solve` or `--no-watch-auto-solve` only when watching.
  - Exclude `pr.wanted: false` even with CI. With watching off, `by-hand` or no eligible PR, skip watch and CI block.
  - Otherwise follow [watch procedure](references/watch-after-push.md) after final push and package or after halt for opened PRs.

- Resolve default base via `~/unix-utils/configs/agents-cli/scripts/resolve-base-ref.py`. Validate explicit literal via `git check-ref-format "refs/heads/<branch>"`.
  - Try `refs/heads/<branch>` then `refs/remotes/origin/<branch>`. Stop if neither exists. Save exact ref and literal.

Group and record via [interview-for-decisions](../interview-for-decisions/SKILL.md) and [client question tools](../personal-environment/SKILL.md) only for multiple candidates (number matches, `plan pick`) or none (`plan path`). Neither defaults. Under `--auto` skip questions and name missing decision in pre-dispatch error. Stop if unresolved. Name `to-plan` for absent plans.

### 1.3. Re-validate all three dependency checks - once, before any execution

For a `Milestone:` plan, verify `Entry requirements` against the collection's local index, even for a single task. Stop if either is missing. Hold each affected item until its outside dependencies are satisfied.

Validate before §2 once per invocation regardless of labels. Never repeat on retry or per PR/task.

```bash
~/unix-utils/configs/agents-cli/scripts/read-plan-tasks.py validate <plan-file>
```

Check task graph, PR graph and missing projected PR dependencies. Last two pass without PR Breakdown or with literal "Single PR." On nonzero stop, report stderr and fix before rerunning.

### 1.4. Worktree setup (only when the developer explicitly asked for a worktree, §1.2)

On request, follow [`references/worktree-setup.md`](references/worktree-setup.md) to create and symlink. Otherwise omit merge-back reminder.

### 1.5. Resolve the PR-labels (only when the arg is a PR-label)

Resolve every label to task IDs via [`references/pr-awareness.md`](references/pr-awareness.md) before §2.

### 1.6. Capture the full-suite baseline (only when §1.2's repo-green gate is on)

Follow [`references/full-suite-baseline.md`](references/full-suite-baseline.md) in order including result handling.

## 2. Seed the whole tasklist upfront, in execution order

Before dispatch create [tasklist](../tasklist/SKILL.md) entries once, even for one task. For every PR list tasks, then reminders after its last task.

### 2.1. One entry per task

One per resolved ID. First `in_progress`, others `pending`. Prefix labeled subjects like `PR-2 · 5. <task title>`. Track only status here. Keep attempts, gate results and repair SHAs in §2.3 JSON for script and Stop hook.

### 2.2. One reminder per batch-end step this run will perform (they survive compaction)

Append separate `[Reminder]` entries per enabled step. Record skips only at §8.4.

```
§8.1 (push, record the branch) - always seed
§8.1 (plan-ID leak check, right after the push) - always seed
§8.2 (quality-gate tail) - seed only when quality_gate.wanted
§8.3 (repo-green gate) - seed only when repo_green_gate.wanted
§8.4 (re-push, open the PR, package) - always seed
```

Number `Batch-end <i>/<N>` in order (3-5 steps), prefix labeled entries with `PR-N ·`. Exclude run values like `BATCH_BASE_SHA`. Mark `in_progress` then `completed` around each step. Complete push as skipped only for `get-push-route.py` output `by-hand`.

### 2.3. Write the state files and notes.md - now, then keep them current

Immediately create `<scratchpad>/notes.md` for §5.5 per [scratchpad](../scratchpad/SKILL.md) and private JSON per unit (always `0600`).

  - `/tmp/implement_<session_id>.json` on a plain `<task-ids>` run.
  - On a PR-label run, create `/tmp/implement_<session_id>_pr<n>.json` for **every label now** (`_pr1`, `_pr2`, …).

#### State file schema

Start each unit with this state.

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

- All units share run-start `start_sha` from `git rev-parse HEAD`. Leave `batch_base_sha` empty until §3.2.
- Copy §1.2 settings including `worktree`, `pr`, `quality_gate.wanted` and `repo_green_gate.wanted`. `base.ref` holds exact ref, `base.branch_override` literal override or `null`. Recover missing `base` from original pre-flight on resume.

- Set `quality_gate.auto_fix`, `watch.wanted` and `watch.auto_solve` per §1.2 (default true). Read each child flag only if `wanted`.
- One `tasks[]` row per ID, `"in_progress"` at dispatch. Set `branch` for stack or task worktree, `worktree_path` only for task worktree.
- Call `task-dependencies PLAN` via [read-plan-tasks](../read-plan-tasks/SKILL.md) once per validated plan. Stop on parser failure. Require one row per selected task.
  - Convert `Task N<TAB>Task A,Task B` to `depends_on` now, keeping every ID (`["3", "5"]` or `[]`). Scheduler checks internal IDs, §3.1 checks external IDs.

- For requested stacks [record order or refusal](references/multi-pr-options.md#stack-state).
- `pr_label` is `""` or `PR-N`. For requested labeled PR set top-level `publication_plan` to private validated copy's absolute path.
- Use `task`, `n`, `result`, `signature` and `at` for ordinary `attempts[]`. The [review writer](references/task-review.md#save-a-task-review) records review attempts.
  - Reuse interrupted state across restarts with `review_assignment`, `head` and `review_history`. Revalidate before dispatch, advancement and gates.

- Copy §1.6 log path, failures and exact Suite inventory to `baseline.log_path`, `baseline.failures` and `baseline.inventory` respectively. Leave empty if disabled.

Persist both artifacts after every change. For interrupted `watching`, [report interruption](references/watch-after-push.md), set `presented` and stop.

Supervise each unit before dispatch and on resume. Preserve pending work across compaction. Record intent before acting and verify before advancing.

Only installation operators may [enable recovery](references/supervision.md#installation-handoff), initially disabled. Workers cannot approve their revision. Missing or stale approval blocks automatic recovery and supervised PR writes. Report why and continue authorized independent work.

For new `pr.wanted: true` units initialize [before checkout or dispatch](references/supervision.md#supervise-a-run) at §2.3. With verified ownership [checkpoint every effect](references/supervision.md#supervise-a-run), including standalone runs.

On startup or resume without a trusted owner, report verified progress and pending PR work for the matching session, client and checkout. Include the unit label, recoveries and evidence. Keep warnings until the user sees them. A reporting match grants no dispatch, retry or continuation.

Standalone runs recheck authority and ownership at dispatch. Normal Stop permits one continuation request per verified step. Check the effect before allowing one same-operation retry for a verified temporary failure. Compaction and worker changes never renew attempts.

Claude Code and Codex hooks lack ownership and wait evidence. [Live checks](../../lib/supervision/live.py) block automatic continuation and retries. Report the gap. Leave active goals to the client and never type into a terminal on a delay.

Respect pauses, policy stops, permissions, pending questions and work already in progress. If evidence or a reply channel is missing, report the reason and hold the affected operation. Continue independent authorized work.

## 3. Start a unit (once per PR, or once for a `<task-ids>` run)

Run §3 once before each unit's first dispatch. Never repeat mid-loop.

### 3.1. Check out this unit's branch - once, here, by the orchestrator

Before checkout or dispatch, including on resume, check this unit's comma-separated task IDs against a [fresh public plan copy](../read-plan-tasks/SKILL.md).

```bash
~/.claude/skills/implement/scripts/check-pr-dependencies-ready.py --tasks <plan-file> <task-ids>
```

Require `[Done]` for external clarify tasks, PR gates and other prerequisites. Stop on failure. Plain IDs keep current branch.

On a PR-label run, ask once. Under `--auto`, run the script and follow its answer without asking.

```bash
~/.claude/skills/implement/scripts/need-git-checkout.py <plan-file> <PR-N>
```

`no` keeps current branch. On `yes` only the orchestrator may [create or resume the PR branch](references/pr-branch-creation.md). Continue either way.

### 3.2. Capture `BATCH_BASE_SHA`, then recap what it sits on

After checkout record HEAD as `BATCH_BASE_SHA` in `batch_base_sha` (§5, §8). Recap `git log <base-branch>..HEAD` in 3-5 lines from messages. Check diffs only for missing rationale. Omit raw log.

### 3.3. Match this unit's task-ids

Match numeric heading prefixes exactly. On duplicates stop and report plan drift since `/read-plan-tasks validate-tasks`. Never guess.

### 3.4. Activate a task

Without a spec, workers track substeps. Log your own on the live tasklist too. Between dispatches the orchestrator only performs these steps.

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

The root reads and prepares the map once per run. Coders cannot dispatch the inspector. Follow [measure-code-changes](../measure-code-changes/SKILL.md) for inspector verification and detector changes. Dispatch inspector only if `/tmp/quality-metrics_<session id>.json` lacks repo/base.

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

The gate converts a Scout within the goal to a finding with `**Scout task**: #<id>` and deletes the task. Scouts outside the goal remain for the human.

### 4.4. Report back

Whenever a worker reports back, [preserve its manual proof and TDD RED evidence](#delivery-evidence) before another dispatch or worktree cleanup.

The agent file (§4.0) defines the report fields.

- **Commits** lists the SHAs §5.1 resolves.
- **Scouts** lists the `[Scout]` items to file per §4.3.
- **Blocked on** appears only for a `blocked` `Status` and names what clears the block (§5.2).

At acceptance log elapsed time, specialist turns, test/review/repair times, cases, defects and missing measurements in session notes. Separate concurrent intervals from elapsed.

#### Delivery evidence

Keep proof at the delivery checkout root so it survives cleanup and later sessions.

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

[Verify results and evidence](../dispatch-and-verify-agent/SKILL.md). Hold missing or failed checks. Resolve each **Commits** SHA (§4.4).

```bash
git cat-file -e <sha>^{commit}
```

Exit 0 confirms existence. Compare artifact or diff with assignment. Missing or unresolved commits, blocks and timeouts require §5.2.

[Save harness reviews](references/task-review.md#save-a-task-review). Use [Coordinate a review](../dispatch-and-verify-agent/SKILL.md) with fresh `harness-reviewer` covering the entire task, prior evidence and findings.

Require current PASS before acceptance or worktree merge. Resume unfinished reviews (§5.2). On recheck or post-PASS edits [verify the approved artifact](references/task-review.md#after-approval). Advance at §5.4.

### 5.2. On failure or a block

Follow [failure and halt](references/failure-and-halt.md) for ordinary attempts, review holds and retries. Obey `implement-loop-state.py` on both clients.

### 5.3. On `stuck` - mark terminal, chain-abort dependents, advance

On `stuck`, follow [`references/failure-and-halt.md`](references/failure-and-halt.md). Mark terminal and block transitive dependents. Mark plan `[Blocked]` and select next available task.

### 5.4. On an accepted `done` - advance

Count the saved review pass once. Otherwise record `result: "pass"`, `signature: "n/a"`. A bare pass cannot close prior findings.

After accepting the entire task, set `status: "done"` and `reason: "done"` in the state file. Mark the plan `[Done]` (§6), file the subagent's `[Scout]` items (§4.3) and use `tasklist_update` to mark the task `completed`.

Run [implement-loop-state.py](scripts/implement-loop-state.py) with `<state-file>`. Resolve review holds via §5.2 before advancing the affected task or its dependents.

- `reconcile-task`. For passes still `in_progress`, [reconcile without recounting](references/failure-and-halt.md#reconcile-a-recorded-pass).
- `next-task`. Repeat only §3.4 for `task`. If `stack.wanted`, dispatch only next eligible `stack.order` ID respecting holds.
  - Otherwise [swarm](../swarm/SKILL.md) coordinates multiple `--eligible-set` IDs via [git-worktrees](../git-worktrees/SKILL.md) with four inputs.
  - Start waves from unit branch HEAD, never `batch_base_sha`. Record `in_progress`, `branch` and `worktree_path` before dispatch.

- `wait`. Wait for siblings, resume unfinished reviews in place (§5.2), rerun verdict after delivery.
- `gates`. Recheck approvals and reconcile legacy history (§5.2). Once all `done`, set `phase: "gates"` and enter §8.
- `halted` (all terminal or dependency deadlock) or `halt-budget` (dispatch budget exhausted) requires §5.5.

**Only the script decides `wait`, `halted` or `gates`**. Never infer a verdict from "the queue looks empty."

### 5.5. Halt - stop where you stand and wait for the human

Follow [`references/failure-and-halt.md`](references/failure-and-halt.md) for conditions, phase, blocked-task notes, skipped steps and clearance.

## 6. Status markers (plan task title)

Only the orchestrator edits markers after loading [`task-status-markers`](../task-status-markers/SKILL.md).

### PR-level status markers (PR Breakdown heading, PR-label runs only)

At §8.1 prefix PR Breakdown heading with `[<status>]` inline by hand using `[Done]` only per [the branch record](references/batch-end-pr-branch-record.md). For stacks write each `**Branch**:` per [`references/stacked-by-task-batch-end.md`](references/stacked-by-task-batch-end.md#where-the-branch-gets-recorded).

## 7. Commit model

Subagents commit at least once per task. For TDD, `tdd-red-verifier` commits planned tests or approves a [temporary regression check](../test-driven-development/SKILL.md). `tdd-green-coder` verifies and commits GREEN. Commit refactors separately per `commit-standards`.

`direct-coder.md` commits once per logical change. Send Scouts uncommitted to root.

Never invoke `/refactor-check`, `/compare-plan-and-tests` or `/quality-gate` automatically **mid-task**. Leave those calls to the user or §8.2's batch-end quality-gate tail.

## 8. Batch end - push, PR, quality gate, repo-green gate & package

Reread §8 on entry after compaction.

Enter only on §5.4 `gates`. Keep `phase` at `gates` through checks. A push cannot complete delivery or authorize continuation.

Run §8.1-8.4 in order over `<BATCH_BASE_SHA>..HEAD` for asynchronous review. For [pending publication](references/failure-and-halt.md#pending-publication) defer only GitHub steps.

### Push & branch record (§8.1)

1. Push first even without PR via [commit-standards](../commit-standards/SKILL.md) with `-u` and literal `git branch --show-current` output. [Stacks replace this step](references/stacked-by-task-batch-end.md).
   - If `~/.claude/skills/implement/scripts/get-push-route.py` prints `by-hand` (main/master), skip all §8 pushes. Package `git rev-list --count @{u}..HEAD` (`<BATCH_BASE_SHA>..HEAD` if `@{u}` fails) and `git push -u origin HEAD`.

   - On push failure, [check what can still proceed](references/failure-and-halt.md#pending-publication) before applying §5.5.

1a. Immediately run `~/.claude/skills/implement/scripts/check-plan-id-leaks.py --base <BATCH_BASE_SHA>`. Commit and re-push fixes until exit 0 before either gate. Queue pushes awaiting GitHub.

  - Reviewers cannot decode `UTAC-<n>`, `DTAC-<n>` or `T<n>` IDs from an uncommitted plan.

  - Example. Write `// Retry the request once after a timeout.` If you cite an acceptance criterion, link to its committed source.

2. After confirmed push or `by-hand` skip, [record labeled branches](references/batch-end-pr-branch-record.md) with `Branch:` and PR `[Done]`. Halt (§5.5) on record failure.

### Optional gates (§8.2 and §8.3)

Follow [enabled gates](references/batch-end-review.md) per PR, bottom-up.

- §8.2 runs `/quality-gate` with PR task IDs and §1.2 auto-fix flag. Only its `compare-plan-and-tests` checks planned tests at final state and writes missing tests. The human handles outstanding findings via `/address-verdicts`.

- If §8.2 is disabled, continue to §8.3. Include "hard metrics not run (quality gate skipped by request)" verbatim in the package. A later run requires a manual `/quality-gate` invocation.

- §8.3 classifies final lint and test results against baseline.
  - If disabled, continue to §8.4. Report no repo-green pass, the policy or developer opt-out and every planned full-suite or repo-wide command §4.1 dropped.

### The review package (§8.4)

Require all tasks `[Done]` or halt (§5.5). Include:

- **Delivery report** linking changelog and verified proofs. List all tasks as `done` with commit SHAs.
- [Results for enabled gates](references/gate-outcomes.md).
- For pre-existing issues [report all Scout decisions](references/gate-outcomes.md#scout-notes).
- Print `git diff BATCH_BASE_SHA..HEAD` with SHA substituted.
- Only with worktree include state path and branch plus "nothing was merged or deleted - merge back and remove it yourself".
- Only for tracker outcomes logged in `notes.md` include each URL and outcome per [`issue-start.md`](references/issue-start.md) Reporting.

### Degraded - modules that vanished mid-run

Only §3.4 claims issues directly. Collect opt-in failures from subagents. They use the user's fallback. Under **Degraded** give module, task and fallback per failure or `N/A - no module was in play` if none reported.

### The review notification - the package's closing block

Print last, without findings or counts except commits.

- **Review starts at `<BATCH_BASE_SHA>`**. Short SHA and subject per unit (previous tip for multiple PRs, invocation start for single unit).
- One line with `<this-PR-label>` or `this batch`, pushed branch, commit count from `git rev-list --count <BATCH_BASE_SHA>..HEAD` and URL only if opened in Finalize. Otherwise end at count.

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
   - Draft once per [gated target](references/stacked-by-task-batch-end.md) bottom-up from final diff and evidence. Never refresh.

5. If opened, verify shared PR proof against final snapshot.

6. Print package ending with review notification. After final package for [eligible watches](references/watch-after-push.md), set `phase` to `watching` and nest `watch-pr`. Finish CI outcome block before step 7.

7. Only here set `phase: "presented"`, then `trash <state-file>`, never `rm`. With last file also run `trash /tmp/implement_<session_id>.expected` if present. Never resume presented batches.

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
