---
name: task-standards
description: "USE PROACTIVELY before creating, splitting, ordering, or classifying a task - in a tasklist, plan, task breakdown, or issue - and before routing a discovered issue, test gap, or wrong doc as Scout, Harness, or Side."
user-invocable: false
instructions-budget: 24
---

# Task standards

How to cut, order, and classify a unit of work, wherever it is recorded. The [tasklist](../tasklist/SKILL.md), [task-breakdown](../task-breakdown/SKILL.md), and [plan-standards](../plan-standards/SKILL.md) skills apply these rules; status markers live in [task-status-markers](../task-status-markers/SKILL.md).

A good breakdown improves three outcomes at once. A small task runs in a small, fresh context, which keeps quality up. A wide dependency graph lets tasks run in parallel. Settling contracts and risky assumptions first prevents rework.

## Task shape

- [Instruction] Give each task one standalone outcome that can be verified on its own.
  - [Why] Independent evidence lets readers see an outcome land while other work continues.

  - [Example] Adding a command and migrating an independent caller get separate tasks with their own commits.

  - [Example] Fixes, checks, and retries that lead to the same outcome belong within the same task.

- [Instruction] Give each task a completion condition in its plan, breakdown entry, or task description.
  - [Why] A named check lets the agent close the task as soon as its own outcome is met.

- [Instruction] Write each task so a fresh-context agent can run it from its brief, acceptance criteria, and file list alone.
  - [Why] A task that needs the producing session's context drags that whole history back in and loses the small-context gain.

- [Instruction] Split a task too big for one commit into sub-steps, one commit each, in build order.
  - [Why] Commit-sized moves let a human land and review progress one piece at a time.

  - [Example] Data model or migration; domain logic; component; client or adapter; consumer wire-up; E2E tests.

- [Instruction] Split a task that needs more than 4 sub-steps into two tasks.
  - [Why] A slice that long is two tasks in disguise, and each task must stay independently dispatchable.

## Ordering and dependencies

- [Instruction] Order tasks by what they unblock, not by the order the feature narrates itself.
  - [Why] Narrative order makes independent work wait on steps it never needed.

- [Instruction] Run first the task that unblocks the most other tasks, counting direct and transitive dependents.
  - [Why] Every day an unblocker waits, everything behind it waits too.

- [Instruction] Carve out a thin task that pins each shared contract, even when no feature step asks for one.
  - [Why] A contract is cheap to write and costly to get wrong; settling it first lets workers build against it in parallel.

  - [Example] An OpenAPI definition, an interface or type file, a DB schema or migration, an event payload shape, a stub endpoint returning fixtures.

- [Instruction] Give the riskiest assumption its own early spike task that proves or kills it before dependent work stacks on top.
  - [Why] Rework cost grows with everything built on the assumption, so fail while the pivot is cheap.

  - [Example] An unproven integration, an unfamiliar library, a performance bet, a design the team argued about.

- [Instruction] Prefer many tasks depending on one thin unblocker over a chain where each task waits for the previous one.
  - [Why] The critical path sets the earliest finish, and a chain makes every task part of it.

- [Instruction] Keep independent tasks on disjoint files or modules, re-cutting the boundary when two would edit the same file.
  - [Why] Two tasks editing one file are sequential in disguise, and parallel workers on it collide.

## Categories and priority

- [Instruction] Give every task exactly one category from this list: `Task` (default), `Feature`, `Spike`, `Debt`, `Refactor`, `Scout`, `Harness`, `Side`, `Reminder`.
  - [Why] One shared list keeps the categories other skills filter on identical in every tool and file.

- [Instruction] Give every `[Scout]`, `[Harness]` and `[Side]` task subject a priority mark right after its category.
  - [Why] I triage by impact, `[Important]` first, and the mark lets me do that without opening each entry.

  - [Example] `[Important]` when code behavior is wrong or unguarded.

  - [Example] `[Recommended]` when a doc, code comment or PR text is outdated or wrong, or a test is missing or flaky.

  - [Example] `[Nit]` when behavior is unchanged and nothing is outdated: structure, naming, duplication, readability, or wording that could read better.

## Routing discoveries

A discovery is a pre-existing issue, test gap, or wrong text noticed during other work. Classify it with the rules below, then record it with [tasklist](../tasklist/SKILL.md).

- [Instruction] **Scout rule** -- auto-add a pre-existing issue to the task list as `[Scout]` when no other discovery rule below applies.
  - [Why] Per-Scout confirmation friction tempts skipping; auto-add neutralizes the temptation and keeps commits clean.
  - [Example] Budget overruns, lint gaps, dead config, type-check failures, circular deps, dead code.

- [Instruction] **Surface every Scout in its own tasklist entry** -- never pre-filter; give each your fix-or-skip prior, and never bundle findings under an umbrella like "investigate the failures".
  - [Why] Only the human, or a qualified fresh judge they requested, triages a scout as now-vs-later - each as its own entry.

- [Instruction] Write each Scout entry with what is wrong, where it is (`path:line`), and the impact if it is left alone.
  - [Why] A bare label made me ask what a Scout meant and what it risked before I could triage it.
  - [Example] Bad: "Scout 1: SOQL limit". Good: "`getSchools` SOQL caps at 10 schools, so an 11th school's sync silently drops. Prior: fix, 1 line."

- [Instruction] Fix an approved Scout whose defect already exists on the default branch in its own small PR, cut from that branch.
  - [Why] Inside a feature PR, the fix waits on that feature's release; I restated this routing in 4 sessions.

- [Instruction] Fix an approved Scout that the current change introduced inside the PR that owns that change.
  - [Why] The fix then reviews, ships and reverts together with the code that caused it.

- [Instruction] Drop a Scout whose defect a later PR in the same stack already fixes.
  - [Why] The fix ships with the stack, so a separate fix is duplicate work.

- [Instruction] File a flaky or missing test inside the current goal as `[Harness]`, not `[Scout]`.
  - [Why] A test gap in the goal's own code is harness work fixed as we go, not a defect for me to triage.

- [Instruction] File a missing test outside the current goal as `[Side]`, not `[Scout]`.
  - [Why] A test the goal does not need is separate work, and a Scout would imply a defect in code the goal never touches.

- [Instruction] File a wrong doc, code comment, or PR text as `[Harness]` with the `[Recommended]` mark, never as a `[Scout]`.
  - [Why] The fix is small and I do not review it, but wrong text misleads the AI and the harness.

- [Instruction] Fix a wrong doc, code comment, or PR text as we go in the PR that owns the text, never in its own PR.
  - [Why] The fix is too small to review on its own, and the owning PR already carries the context.

- [Instruction] Never raise a Scout from a commit-message fix.
  - [Why] A commit-message fix changes no code, so a Scout raised during it is about code the task never touched.
