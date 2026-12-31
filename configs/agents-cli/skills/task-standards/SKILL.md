---
name: task-standards
description: "Use when creating, ordering or classifying tasks or discovering a pre-existing issue, test gap, incorrect text, broken global tool or repeated violation. Route Scouts, Harness repairs and Side work."
user-invocable: false
instructions-budget: 16
---

# Task standards

Use these rules to split, order and classify tasks in a [tasklist](../tasklist/SKILL.md), [breakdown](../task-breakdown/SKILL.md) or [plan](../../formats/plan/FORMAT.md). See the [task format](../../formats/task.md) for entry fields.

See [task-status-markers](../task-status-markers/SKILL.md) for status markers.

Use [PR scope and release policy](references/pr-policy.md) to split work across PRs, assign gates or assess a release exception.

- [Instruction] Read [discovery routing](references/routing-discoveries.md) before you classify or assign an issue you find, or resolve an approved Scout.
  - [Why] The discovery type decides who approves the fix and where it belongs.

Small tasks help agents do good work without the original conversation. Agents can work in parallel on independent tasks. Agreeing on shared interfaces and testing risky assumptions early prevents rework.

## Task shape

- [Instruction] Give each task one independently verifiable outcome.
  - [Why] Readers can verify one outcome while other work continues.

  - [Example] Adding a command and migrating an independent caller get separate tasks with their own commits.

  - [Example] Fixes, checks, and retries that lead to the same outcome belong within the same task.

- [Instruction] Name the outcome in each task's title. If a new step or note would stretch the title, split by standalone outcome or retitle.
  - [Why] A title that undersells the scope hides work from anyone choosing tasks by title.

- [Instruction] State how to tell when each task is done in the plan, breakdown entry, or task description.
  - [Why] A specific check lets the agent close the task as soon as it has verified the result.

- [Instruction] Write each task so an agent new to the work can complete it using only the brief, acceptance criteria, and file list.
  - [Why] An agent that depends on the original conversation has to reload that history for every task.

- [Instruction] If a task is too big for one commit, list the steps in the order you need to build them. Give each step its own commit.
  - [Why] A human can review and merge one commit at a time.

  - [Example] Start with the data model or migration. Then implement the domain logic, component and client or adapter. Connect the consumer and add end-to-end tests.

- [Instruction] Split a task that needs more than 4 sub-steps into two tasks.
  - [Why] A longer sequence combines work that agents could handle independently.

## Ordering and dependencies

- [Instruction] Order tasks by what they unblock, including shared verification tools as prerequisites for every task that needs them.
  - [Why] A broken checker can block several workers even when their edits touch separate files.

  - [Example] Repair the shared Pyright configuration before dispatching tasks whose tests need it. Independent tasks can start immediately.

- [Instruction] Start with the task that unblocks the most other tasks. Count every task that depends on it, directly or indirectly.
  - [Why] Delaying that task delays every task that depends on it.

- [Instruction] Create a small task to define each shared contract, even if no feature step requests one.
  - [Why] Agreeing on the contract early lets workers build in parallel without costly changes later.

  - [Example] An OpenAPI definition, an interface or type file, a DB schema or migration, an event payload shape, a stub endpoint returning fixtures.

- [Instruction] Test the riskiest assumption in its own early experiment (a spike). Run it before starting any work that depends on the assumption.
  - [Why] The more work relies on a false assumption, the more you have to redo.

  - [Example] An unproven integration, an unfamiliar library, an assumption about speed, or a design the team argued about.

- [Instruction] End every spike with a report, one or more follow-up tasks, or both. Name that output in the spike's done criterion.
  - [Why] Findings that leave no artifact are lost, and nobody acts on them.

- [Instruction] Prefer tasks that share one small prerequisite over a chain in which each task waits for the previous one.
  - [Why] When tasks must run one at a time, a delay in any task delays the whole project.

- [Instruction] Assign independent tasks separate files or modules. Adjust their scope if two tasks would edit the same file.
  - [Why] Workers editing the same file must coordinate their changes or risk conflicts.

## Categories and priority

- [Instruction] Give every task exactly one category. Choose from `Task` (default), `Feature`, `Spike`, `Debt`, `Refactor`, `Scout`, `Harness`, `Side`, and `Reminder`.
  - [Why] Skills can filter tasks by category across tools and files.

- [Instruction] Give every `[Scout]`, `[Harness]` and `[Side]` task subject a priority mark right after its category.
  - [Why] I triage by impact, `[Important]` first, and the mark lets me do that without opening each entry.

  - [Example] Apply the [finding rubric](../../formats/finding/FORMAT.md#severity). An inherited wrong total stays `[Scout][Important]` pending authorization. A documented test gap earns `[Recommended]`. An optional wording preference earns `[Nit]`.
