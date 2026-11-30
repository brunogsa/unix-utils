---
name: implement
description: "Execute plan_[slug].md tasks end-to-end as fresh-context subagents, fully async. Trigger: /implement [id(s)] or natural language (\"let's implement that\", \"implement this plan\") when a plan_[slug].md exists."
words-budget: 4096
---

## Usage

```
/implement <task-ids> | <PR-label(s)> [--auto] [--watch | --no-watch] [--watch-auto-solve | --no-watch-auto-solve]
```

The watch flags pre-answer §1.2's two watch defaults; [`references/watch-after-push.md`](references/watch-after-push.md) owns them.

`--auto` asks no question at all, even one that would arise mid-run.

A question with a documented default (§1.2) takes it, or takes the value the invocation pre-answered.

A question with neither stops the run with an error naming that question: the plan pick, the plan path, or `git branch -d` refusing to delete a half-built branch.

`<task-ids>` is one numeric task prefix or a comma-list (1 space after commas) - `5`, or `1, 2, 3` - from the plan in CWD.

Each ID must match one plan heading's numeric prefix; colliding ids make the plan malformed, rejected by §1.3's checker.

`<PR-label(s)>` is `PR-N` or a comma-list, same convention - `PR-1`, or `PR-1, PR-2` - from the plan's PR Breakdown, resolving to its own task-id list.

See [`references/pr-awareness.md`](references/pr-awareness.md), loaded whenever the arg is a PR-label.

## Execution model - orchestrator + per-task subagents

`/implement` is **fully async**: it runs the batch and hands you the finished commits - the only handshake is the batch-end review. Two roles:

- **Orchestrator** (this session) - pre-flight, tasklist, dispatch, post-commit verification, batch-end report. Holds only orchestration state - the **only** role that spawns subagents.

- **Task subagent** - one fresh context per task: run its lane's cycle (§4.0), self-verify, commit, report.
  - Re-grounds from durable artifacts (the plan, spec when one exists, `git log`), not session history.

Run subagents on **Sonnet** (mechanical); keep orchestrator on stronger model.

§5.4 picks each dispatch: tasks with satisfied dependencies and no shared files go **in parallel**, every other one sequentially.

### Two delivery shapes, chosen at §1.2 - never by the plan

A **unit** is one `PR-N` entry, or the `<task-ids>` run when the plan has no PR Breakdown.

**Not stacked** (default) makes the unit one PR, its tasks landing as commits; **stacked** (opt-in) makes each task its own PR, layered into one stack.

This turns the unit strictly sequential - §5.4's parallel dispatch is off.

The plan reads the same either way - [`references/stacked-by-task.md`](references/stacked-by-task.md) owns the choice.

### A PR-label run is the same batch flow, repeated once per PR

`/implement PR-1, PR-2` resolves each label to its own task-id list, then runs **§3 through §8** once per PR, strictly in order.

§1 and §2 never repeat per PR - they run once.

Per-PR iteration order, the fail-fast stop predicate, label resolution, branch creation and recording, and each PR's gate/quality-gate/diff scoping live in [`references/pr-awareness.md`](references/pr-awareness.md), loaded only on a PR-label run.

### Chain-abort, with no human gate

- **Blocked on something only the human can resolve** (missing access, upstream API down, open decision): record it, never guess past it.
  - Keep running the tasks that don't depend on it until nothing runnable is left (§5.5).

- **Work that fails verification** → re-dispatch the same task with the failure as feedback; the verdict script decides the attempt count (§5.2), surfaced only if it still fails.

## 1. Pre-flight (orchestrator)

This skill **never merges or deletes §1.2's worktree**; `parallel-worktrees` carves that exception for it.

**§1.1-§1.6 and §2 run once per invocation**, in that order, before execution; §3 starts each unit.

**Add a lightweight tasklist tracking entry for any §1.4-§1.6 step before running it**, when that step takes non-trivial wall-clock (worktree creation, dependency install/build, baseline capture) - flip it `in_progress`/`completed` around the step.

### 1.1. Locate the plan (and spec)

Glob in CWD (top-level only):

```bash
ls -1 plan_*.md spec_*.md 2>/dev/null
```

Resolve candidates with this decision tree - it never prompts; ambiguity becomes §1.2's plan-pick question, the one pre-flight question with no default:

- **Exactly one plan and one spec** → use both; print the resolved paths.
- **Multiple plans (or multiple specs)** → the plan-pick question lists the matches numbered; pair each plan with the spec sharing its `<slug>`.
- **No plan found** → §1.2 asks for the path; if none provided, **hard-stop** with nothing executed, naming `to-plan` as how to produce one.
- **Plan but no spec** → proceed plan-only, spec is optional context.

A plan present means proceed, the plan file its only input, through the user's own `tdd-coder`, `quality-gate`, `create-pr` and `address-pr-comments`.

`implement`'s one Linear write is §3.4's: when a task starts, assign its PR's issue to the user and set it In Progress. Every other Linear write belongs to `sdd-to-linear`, and `implement` runs no drift detection. It has no module opt-in to offer on any machine, so it never asks one - §3.4's claim runs whenever the Linear module is enabled.

### 1.2. Pre-flight defaults, stated - never asked

Take a default for every run option below, then state the chosen values in chat as assumptions, in one block, before the first dispatch.

Each default matches what the run would pick anyway, so asking only delays the dispatch.

The stated block keeps every assumption visible and correctable.

A choice the developer already wrote in the invocation or conversation overrides its default - read it, never ask it.

Examples of such a choice: "no PRs", "stack it", "skip quality-gate".

Mid-run `.env` needs are self-served (copied from the original checkout), never asked.

- **Worktree**: no - an explicit request turns it on, and §1.4 creates it from HEAD and symlinks files in.
- **Draft PR at batch end**: yes - decides the PR only.
  - No when the repo's own CLAUDE.md says to commit directly to the default branch with no PR, as a sole-maintainer repo does.
  - Resolve the ticket ID per [`ticket-id.md`](../create-pr/references/ticket-id.md) without asking; when it stays open, use none and say so in the block.

- **Stacked delivery, each task its own PR**: no - see "Two delivery shapes" above.
  - Only an explicit developer request loads [`references/stacked-by-task.md`](references/stacked-by-task.md): it owns two gates that can overrule the request, and the layer order.
  - A default run loads nothing from it.

- **PR count over 4**: a warning in the stated block, never a question or a stop - under `--auto` too.
  - Count the PRs this run opens: in-scope `PR-N` entries, or in-scope tasks when stacked.

  - It recommends running the first 4 PRs (e.g. `/implement PR-1, PR-2, PR-3, PR-4`), merging them, then planning the rest.

  - The run proceeds with every PR unless the developer narrows it.

  - Why: each PR past 4 is one more branch to sync on every change below it, and a 12-PR stack cost hours per sync round.

- **Quality-gate batch-end tail**: yes, with auto-fix yes - decides whether §8.2 runs `/quality-gate`, and with which flag.
  - Auto-fix yes passes `--auto`: a fresh judge rules each finding Fix or Skip, every Fix applies, then one fix review reports on the commits.
  - Auto-fix no passes `--report-only`: only `test-sdd` findings apply and the rest wait for you.

- **Repo-green gate at batch end**: yes, independent of the quality-gate choice.
  - Yes runs BOTH §1.6's baseline capture and §8.3's batch-end gate; no runs NEITHER.
  - The gate classifies pre-existing red only by diffing against a baseline, so a gate with none never terminates.

- **Watch CI after the last push**: yes, with auto-solve of review threads yes - an answer independent of the quality-gate's auto-fix choice.
  - Yes starts `watch-pr` after the run's last push, per [`references/watch-after-push.md`](references/watch-after-push.md), which owns the flags, the cases that start no watch, and the interrupted-watch report.

- **Base branch**: `~/unix-utils/configs/ai-docs/agents-cli/scripts/resolve-base-ref.sh`'s output.

Ask only what has no default, in one ask-me call (the glossary's "ask me"):

- **Plan pick**, only when §1.1 found multiple candidates.
- **Plan path**, only when §1.1 found no plan - if still not provided, stop (§1.1).

Under `--auto` ask neither: stop with an error naming `plan pick` or `plan path`, before any dispatch.

Record all chosen values - §2.3 persists them to the state file.

### 1.3. Re-validate all three dependency checks - once, before any execution

Run all three checkers on the resolved plan, before §2 seeds anything:

```bash
~/.claude/skills/spec-driven-development/scripts/check-tasks-dag.sh <plan-file>
~/.claude/skills/spec-driven-development/scripts/check-pr-dag.sh <plan-file>
~/.claude/skills/spec-driven-development/scripts/check-pr-task-projection.py <plan-file>
```

The first two validate one graph each in isolation - the Task Breakdown's, and the PR Breakdown's.

A plan can pass both and still be wrong: an early-PR task can depend on a later-PR task never listed.

§2.3's "absent id counts as satisfied" rule then dispatches it early - caught only by `check-pr-task-projection.py`.

**All three run once per invocation, PR-label or not** - never again per task, per PR, or on retry.

The last two pass trivially with no PR Breakdown, or the literal "Single PR." escape.

The plan stays hand-editable - a later edit can reintroduce a cycle, dangling dependency, or duplicate id.

A non-zero exit stops the run: surface the stderr diagnostic and fix the plan before re-invoking.

### 1.4. Worktree setup (only when the developer explicitly asked for a worktree, §1.2)

Creation and file-symlink mechanics live in [`references/worktree-setup.md`](references/worktree-setup.md). On a no, the batch-end package omits the merge-back reminder.

### 1.5. Resolve the PR-labels (only when the arg is a PR-label)

Resolve every `PR-N` in the arg to its task-id list, before §2 seeds anything.

Resolution and per-PR branch creation live in [`references/pr-awareness.md`](references/pr-awareness.md), loaded here.

### 1.6. Capture the full-suite baseline (only when §1.2's repo-green gate is on)

Commands, ordering, and result handling live in [`references/full-suite-baseline.md`](references/full-suite-baseline.md), loaded here.

## 2. Seed the whole tasklist upfront, in execution order

Before dispatching anything, create every tasklist entry the run will need, top-to-bottom - the list *is* the run's timeline.

Within each batch: **tasks first, then that batch's batch-end reminders**, since reminders fire after the last task lands.

On a PR-label list this covers **every** PR: PR-1's tasks → PR-1's reminders → PR-2's tasks → PR-2's reminders, and so on.

The per-PR loop never repeats this step.

### 2.1. One entry per task

Create one entry for **every** task-id the run resolved - never just the first. Mark the run's first task `in_progress` and every other one `pending`.

On a PR-label run, prefix each subject with its owning label: `PR-2 · 5. <task title>`.

The tasklist carries **status only** - attempt counts, gate outcomes, and fix SHAs live in the JSON state file (§2.3).

AGENTS.md's `metadata` rule yields here: the verdict script and Stop hook are shell processes blind to it.

### 2.2. One reminder per batch-end step this run will perform (they survive compaction)

After a batch's task entries, seed a **separate** `[Reminder]` entry per AGENTS.md's category for each batch-end step this run will perform.

Never one shared chain: one `completed` flag per task would hide step-level skips and failures.

**A step §1.2 turned off gets no entry at all** - not seeded, not seeded-then-skipped:

```
§8.1 (push, record, open draft PR) - always seed
§8.1 (plan-ID leak check, between the push and the PR dispatch) - always seed
§8.2 (quality-gate tail) - seed only when quality_gate.wanted
§8.3 (repo-green gate) - seed only when repo_green_gate.wanted
§8.4 (re-push, refresh PR description, package) - always seed
```

Number the entries seeded as `Batch-end <i>/<N>` in the fixed order above.

`N` is however many of the five apply (3, 4, or 5); `i` is that step's position among the seeded ones.

Prefix each with the owning `PR-N ·` on a PR-label run.

Flip each to `in_progress` when its step starts and `completed` when it lands. The push reminder completes as skipped only when get-push-route.py prints by-hand.

A turned-off step's skip is recorded only in the batch-end package (§8.4), never as a tasklist entry.

Keep the subjects free of run-specific values like `BATCH_BASE_SHA` - a subject needing them couldn't be seeded upfront.

### 2.3. Write the state files and notes.md - now, then keep them current

Create the run's durable state **immediately after §2.2's reminders land**, never at the end. Two artifacts:

- **One JSON state file per unit** - the machine-checkable record the scripts and hooks read.
  - `/tmp/implement_<session_id>.json` on a plain `<task-ids>` run.
  - `/tmp/implement_<session_id>_pr<n>.json` per PR on a PR-label run (`_pr1`, `_pr2`, …) - one per label, **all created now**, never lazily.

- **`<scratchpad>/notes.md`**, per AGENTS.md's Note-taking discipline. Holds what the JSON cannot: blocked-task notes (§5.5).

Each state file's shape and field meanings live in [`references/state-file.md`](references/state-file.md), loaded here.

**Update both artifacts as they go** - every flip, attempt, verdict, report path, and block; a compaction or kill keeps only what's on disk.

**There's no resume path.** A leftover state file is stale: delete it and start over - re-deriving half-finished state costs more than re-running it.

One leftover is reported first, not deleted silently: phase `watching` means the session closed during the nested watch.

Report it as "interrupted", write phase `presented`, and resume nothing, per [`references/watch-after-push.md`](references/watch-after-push.md).

## 3. Start a unit (once per PR, or once for a `<task-ids>` run)

§3 is the per-unit entry: run it once before that unit's first dispatch, never again mid-loop.

### 3.1. Check out this unit's branch - once, here, by the orchestrator

**Only the orchestrator ever creates or switches a branch.**

Every task in the unit commits on the branch this step leaves checked out.

On a plain `<task-ids>` run there's nothing to do: the run stays on the current branch.

On a PR-label run, ask once (under `--auto`, never ask: run the script and act on its answer), then act:

```bash
~/.claude/skills/implement/scripts/need-git-checkout.sh <plan-file> <PR-N>
```

`no` → dispatch this PR's tasks on the current branch. `yes` → create this PR's branch now, per [`references/pr-branch-creation.md`](references/pr-branch-creation.md).

### 3.2. Capture `BATCH_BASE_SHA`, then recap what it sits on

Capture HEAD as `BATCH_BASE_SHA` **after** §3.1's checkout - the branch decides what this batch is measured against.

Write it into this unit's state file as `batch_base_sha`; §5 and §8 both read it back from there.

Recap the work this unit builds on, in 3-5 lines, from `git log <base-branch>..HEAD`.

**Read the commit messages, not the diff** - bodies carry the *why*; open it only when the message doesn't say.

Don't dump the log into chat.

### 3.3. Match this unit's task-ids

Exact-match each task-id against the numeric prefixes of the plan's task headings.

A prefix matching more than one heading means the plan changed underneath the run - §1.3's `check-tasks-dag.sh` already rejected duplicate ids. Stop and say so; never guess the heading.

### 3.4. Activate a task

Per task, as it becomes the active one - the only orchestrator work between two dispatches:

- `tasklist_update` that task to `in_progress`. Task-level status only; sub-steps never become tasklist items.
- Give it a **breadcrumb** - a coarse outline of its sub-steps (e.g. the plan's acceptance-criteria titles).
- **Claim its Linear issue** per [`references/linear-issue-start.md`](references/linear-issue-start.md); a Linear failure never halts the run.
  - Only when `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-enabled-modules.py`, run once per run, prints `linear=true`.
  - Only when the task's `### PR-N.` entry has a non-empty `**Linear**:` field with no outcome recorded in `notes.md` yet.

**The checklist file is the subagent's, end to end.** The orchestrator supplies only the `<run-label>` key that names it.

On a tdd-coder-lane task (§4.0), that key becomes the checklist path `/tmp/tdd-coder_substeps_<run-label>.md`, per §4.1 - path, contents, and re-dispatch resume live in `~/.claude/agents/tdd-coder.md`; edit that file and this section together.

A direct-coder-lane task has none: `direct-coder.md` runs no cycle to log.

### 3.5. Mid-flight sub-steps

When a helper or drift surfaces mid-task, the subagent inserts new RED-GREEN lines into its checklist after the current step, then reports the deviation (§4.4).

## 4. Dispatch the task subagent

### 4.0. Pick the lane, per task

Run `~/.claude/skills/spec-driven-development/scripts/extract-planned-tests-for-task.sh <plan-path> <task-N>` before dispatch: non-empty stdout → `tdd-coder`, §4.1; empty stdout → `direct-coder`, [`references/direct-coder-dispatch.md`](references/direct-coder-dispatch.md) - AGENTS.md's Subagents section owns why.

Exit 1 (malformed task section) is a plan defect, not a lane choice - stop, per §1.3's non-zero-exit rule.

§5.4's `parallel-worktrees` wave dispatches per-lane: check every eligible id, then spawn each lane's subset as its own batch - never one mixed dispatch.

Spawn one fresh-context `agent(subAgent=<lane>, title=Implement task <N>: <task subject>)` per task, in the background - only a background dispatch can carry the Monitor cap below.

Model is omitted: each agent file pins its own model and the subagent-model-guard hook enforces it.

Cap the dispatch with a 30-minute `Monitor` timeout (`timeout_ms: 1800000` - the tool's maximum).

On expiry, call `TaskStop` on the subagent - the dispatch resolves as a `timeout`, which §5.2 records and obeys like a `fail`.

Before the first dispatch that needs it, load [`references/coder-metrics-check.md`](references/coder-metrics-check.md): coders cannot spawn the inspector, so you build the tool map and relay their `ask` records.

The subagent runs the per-task lifecycle. Its invariant discipline lives in its own agent file: `tdd-coder.md` or `direct-coder.md`.

The prompt pushes only the per-task data below.

### 4.1. Context contract - tdd-coder lane

Push a `Context`/`Units`/`Verification`/`Optional` block verbatim, using `tdd-coder.md`'s Inputs field names; the subagent pulls nothing from CWD.

Read Units (ACs), Verification, and Files from the task's `## Task Details` entry; fall back to `### N.` only on an old-shape plan, never silently on a new-shape one.

- **Context**: the task's heading and brief description, plan's own words.
- **Units**: the task's ACs and planned-test titles, one unit per forcing case, in the plan slice's order.
  - Cap one dispatch at **3 units**; a bigger task splits into ≤3-unit dispatches, each its own `<run-label>`. `tdd-coder.md` forbids self-splitting; enforce it here.
  - Even a single-unit dispatch has auto-compacted before, so keep the pushed prompt small.
  - Chunks of one task run **sequentially**, never in parallel - same branch, same git index. Cross-task parallelism stays with `parallel-worktrees` (§5.4).
  - Give a later chunk's **Context** a one-line summary of earlier chunks' landing, plus `base:`, so it can `git log` the *why*.
  - A test and the change it covers are **one unit, never two**: `tdd-coder` commits one per unit; splitting them violates commit-standards.

- **Verification**: the task's **task-scoped verification commands only**, when the plan names any.
  - Strip any repo-wide/full-suite command (e.g. `test:agentic`, `yarn lint`) before pushing - a subagent verifies only its own change.
  - A stripped requirement isn't dropped: §8.3's gate re-covers it when on; §8.4's package names it when off.
  - When the plan names none, **omit the field**; `tdd-coder.md` derives one, and [`derived-verification.md`](references/derived-verification.md) says how to check it.

- **Optional**:
  - `files:` - the task's **Files (logical order)** list as the **starting set** - touch more when needed, per §4.3.
  - `references:` - `plan_<slug>.md`, plus `spec_<slug>.md` when one exists.
  - `base:` - `BATCH_BASE_SHA` and the base branch.
  - `worktree:` - left unset: a single-worktree run sits inside that worktree via CWD (§1.4); a per-task worktree routes through `parallel-worktrees`'s four-input contract (§5.4).
  - `<run-label>` - this task's number.

Everything else is baked into `tdd-coder.md`. Don't re-push any of it.

### 4.2. Mid-execution design forks - the subagent never spawns a reviewer

`tdd-coder.md` owns how it resolves a fork the plan didn't pre-decide; only the outcome reaches you (§4.4) - a **soft** fork as a Deviation, a rare **hard** one as `blocked`.

### 4.3. Routing mid-execution discoveries

Anything outside the task's core work routes through three channels `tdd-coder.md` defines: **Drift** (fix in place), **abstract-in-place** (dissolve into the code), **Scout** (leave it, return it) - `direct-coder.md` shares only Drift and Scout.

**Only Scouts and Deviations need you**: route each by kind per [`references/unplanned-addition-routing.md`](references/unplanned-addition-routing.md).

The gate turns an in-goal scout into a finding (its `**Scout task**: #<id>` line) and deletes the task; an off-goal one stays for the human.

### 4.4. Report back

The dispatched lane's agent file authors the report's full shape (§4.0) - restating it here would duplicate it.

Three of its fields drive this section:

- **Commits** - the SHAs §5.1 resolves.
- **Scouts** - the `[Scout]` items you file per §4.3.
- **Blocked on** - present only on a `blocked` `Status`; names what clears it for §5.2.

## 5. Accept, retry & advance (orchestrator)

The loop advances on the subagent's report; §8.2 reviews the diff once, at the end.

### 5.1. Accept the result - the reported commits exist

**The orchestrator does not verify the work itself** - it re-runs nothing, reads no checklist, and dispatches no reviewer.

Its one check: every SHA the subagent reported under **Commits** (§4.4) resolves to a real commit.

```bash
git cat-file -e <sha>^{commit}
```

Run it once per reported SHA; exit 0 on all of them is the pass - existence only, never content.

- **`done`, every reported SHA resolves** → §5.4, which records the attempt.
- **`done`, any SHA missing or none reported** → §5.2, like any other failure.

A `blocked` report (§4.4) or a §4 timeout skips the check and goes straight to §5.2.

### 5.2. On failure or a block - record the attempt, obey the verdict

Entry: a reported commit that doesn't resolve (§5.1), a §4 timeout, or a self-reported `blocked` (§4.4) - all three take the same path.

Recording the attempt, running `implement-loop-state.py`, and obeying its `retry` / `stuck` / `halt-budget` verdict live in [`references/failure-and-halt.md`](references/failure-and-halt.md).

It also covers verdict semantics, attempt-recording fields, and the `debug-standards` load.

### 5.3. On `stuck` - mark terminal, chain-abort dependents, advance

Entry: `implement-loop-state.py` verdicted `stuck` (§5.2).

Marking the task terminal, chain-aborting dependents transitively, flipping the plan to `[Blocked]`, and picking (or not) the next task live in [`references/failure-and-halt.md`](references/failure-and-halt.md).

### 5.4. On an accepted `done` - advance

Record the attempt with `result: "pass"`, `signature: "n/a"`.

Flip that task to `status: "done"` and `reason: "done"` in the state file - before calling the verdict script. On a chunk that isn't the task's last (§4.1), leave it `in_progress` instead.

The script picks by `status`, so a passed task left `pending` gets re-dispatched later.

Also flip the plan to `[Done]` (§6), file the subagent's `[Scout]` items per §4.3, and `tasklist_update` its tasklist status to `completed`.

Run `~/.claude/skills/implement/scripts/implement-loop-state.py <state-file>` and obey the verdict:

- **`next-chunk`** → the `task` field's task passed a chunk and is still `in_progress`; dispatch its next chunk (§4.1).
  - Had that been its last chunk, flip it to `done` and re-run this verdict instead.

- **`next-task`** → its `task` field names the next task-id; re-run §3.4 on it. §1, §2, and §3.1-§3.3 don't repeat.
  - **When `stack.wanted` is true, take the next id from `stack.order` instead**, and dispatch that one alone (`stacked-by-task.md`'s "Stacked mode is strictly sequential" covers why).

  - When `--eligible-set` returns several ids, dispatch them all at once instead: load `parallel-worktrees`.
    - It names its own four inputs; bind its base to this unit branch's HEAD at wave time, never `batch_base_sha`.

    - Its ledger is this state file: it writes `in_progress`, `branch`, and `worktree_path` before each spawn.

- **`wait`** → a dispatched sibling hasn't reported yet. Dispatch nothing, take no halt action, and re-run this verdict once its report lands.
- **`gates`** → **every** task in this unit is `done`. Set `phase: "gates"` and go to §8's batch end.
- **`halted`** → every task is terminal (blocked or stuck), or a same-unit dependency deadlock leaves pending tasks with unsatisfied `depends_on`. Go to §5.5.

- **`halt-budget`** → the unit's dispatch budget is exhausted. Go to §5.5.

**Only this script decides `wait`, `halted`, or `gates`** - never infer any of them from "the queue looks empty."

### 5.5. Halt - stop where you stand and wait for the human

The entry list, state-file phase, notes.md's blocked-task record, unrun remaining steps, and the release condition live in [`references/failure-and-halt.md`](references/failure-and-halt.md).

## 6. Status markers (plan task title)

**Only the orchestrator edits these markers - the task subagent never touches them.**

Marker vocabulary, placement, and semantics live in [`plan-status-markers`](../plan-status-markers/SKILL.md); load before any status edit.

### PR-level status markers (PR Breakdown heading, PR-label runs only)

A PR-label run's PR Breakdown heading gets the same `[<status>]` prefix at its own §8.1. Only `[Done]`, inline, never scripted. Format/timing: `references/batch-end-pr-branch-record.md`'s "Branch record & PR-level status marker".

On a stacked run each task heading also carries a layer `**Branch**:` field, written at that same §8.1 - see [`references/stacked-by-task-batch-end.md`](references/stacked-by-task-batch-end.md#where-the-branch-gets-recorded).

## 7. Commit model

The **subagent** produces the commits: a task lands **at least 1 commit**.

tdd-coder lane: RED + GREEN share one commit; a refactor lands as its own, per `commit-standards`. direct-coder lane: one commit per logical change, per `direct-coder.md`.

Scouts are never committed by the subagent - they route to the orchestrator per §4.3.

Never auto-invoke `/refactor`, `/auto-review`, `/test-sdd`, or `/quality-gate` **mid-task** - those belong to the user, or to §8.2's batch-end quality-gate tail.

## 8. Batch end - push, PR, quality gate, repo-green gate & package

**Entry: `phase` is `gates`**, set only by §5.4's `gates` verdict.

Run the batch-end flow over `<BATCH_BASE_SHA>..HEAD`, then present the batch for your async review.

- [Instruction] Get `~/.claude/skills/implement/scripts/check-plan-id-leaks.py --base <BATCH_BASE_SHA>` to exit 0 right after §8.1's push and before its PR dispatch, committing and re-pushing a fix for each line it prints.
  - [Why] A plan `AC-<n>`/`T<n>` ID in code points at a plan never committed, so the PR ships shorthand no reviewer can decode.

  - [Example] Bad: `// AC-9 T4`. Good: the rule in plain language, or a committed doc cited as `// AC-4 - docs/designs/<doc>.md#ac-4`.

**Stage order: §8.1 → §8.2 → §8.3 → §8.4**, strictly serial, each waiting for the previous to land:

- **§8.1 - push the branch, record it, open the draft PR via the pr-creator agent.** The push is unconditional unless `~/.claude/skills/implement/scripts/get-push-route.py` prints `by-hand` (main/master); only the PR is opt-in.

- **§8.2 - the quality-gate tail.** One `/quality-gate` run scoped to this unit's task-ids, with §1.2's auto-fix flag. Skipped entirely when §1.2 turned it off.
  - Findings it leaves unapplied are the human's, via `/address-verdicts`.

- **§8.3 - repo-green gate.** Full lint + full test suite, repo-wide, fixed in a loop until green. Skipped entirely when §1.2 turned it off.

- **§8.4 - re-push, refresh the PR description, package & finalize.** The re-push and the package refresh are skipped when §8.2 and §8.3 landed no commits.
  - The description refresh through `pr-creator` still runs, so the stamp and the unreviewed list are current.

**After §8.4 prints the package of the run's last unit**, the watch starts when §1.2's watch default is yes: `phase` becomes `watching`, `watch-pr` runs nested, and `presented` is written only after its CI outcome block, per [`references/watch-after-push.md`](references/watch-after-push.md).

§8.1 runs first because it opens a **draft** PR whose description §8.4 later refreshes against the final diff - [`references/batch-end-review.md`](references/batch-end-review.md) covers why.

`/quality-gate`'s `test-sdd` leg carries this run's **only** planned-test check, read against the batch's final state, and writes any tests it finds missing.

Every dispatch contract, package content, the Finalize step order, and the §5.5 halts on a red repo, a failed push, or a failed PR dispatch live in [`references/batch-end-review.md`](references/batch-end-review.md).

**Load on entry, read late** - by batch end, compaction has usually dropped whatever you read earlier.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
