---
name: task-standards
description: "USE PROACTIVELY before creating, splitting, ordering, or classifying a task - in a tasklist, plan, task breakdown, or issue - and before routing a discovered issue, test gap, or wrong doc as Scout, Harness, or Side."
user-invocable: false
instructions-budget: 14
---

# Task standards

The [tasklist](../tasklist/SKILL.md), [task-breakdown](../task-breakdown/SKILL.md), and [plan-standards](../plan-standards/SKILL.md) skills use these rules to split, order and classify tasks.

See [task-status-markers](../task-status-markers/SKILL.md) for status markers.

Small tasks help agents maintain quality in a fresh context. Independent tasks can run in parallel. Agreeing on contracts and testing risky assumptions early prevents rework.

## Task shape

- [Instruction] Give each task one standalone outcome that can be verified on its own.
  - [Why] Readers can verify one outcome while other work continues.

  - [Example] Adding a command and migrating an independent caller get separate tasks with their own commits.

  - [Example] Fixes, checks, and retries that lead to the same outcome belong within the same task.

- [Instruction] Give each task a completion condition in its plan, breakdown entry, or task description.
  - [Why] A named check lets the agent close the task as soon as its own outcome is met.

- [Instruction] Write each task so a fresh-context agent can run it from its brief, acceptance criteria, and file list alone.
  - [Why] An agent that depends on the original conversation has to reload that history for every task.

- [Instruction] Split a task too big for one commit into sub-steps, one commit each, in build order.
  - [Why] A human can review and merge one commit at a time.

  - [Example] Data model or migration; domain logic; component; client or adapter; consumer wire-up; E2E tests.

- [Instruction] Split a task that needs more than 4 sub-steps into two tasks.
  - [Why] A longer sequence combines work that agents could handle independently.

## Ordering and dependencies

- [Instruction] Order tasks by what they unblock, regardless of the order in the feature description.
  - [Why] Following the description in order can delay work that has no dependencies.

- [Instruction] Run first the task that unblocks the most other tasks, counting direct and transitive dependents.
  - [Why] Delaying that task delays every task that depends on it.

- [Instruction] Create a small task to define each shared contract, even if no feature step requests one.
  - [Why] Agreeing on the contract early lets workers build in parallel without costly changes later.

  - [Example] An OpenAPI definition, an interface or type file, a DB schema or migration, an event payload shape, a stub endpoint returning fixtures.

- [Instruction] Test the riskiest assumption in its own early spike before starting any work that depends on it.
  - [Why] The more work relies on a false assumption, the more you have to redo.

  - [Example] An unproven integration, an unfamiliar library, a performance bet, a design the team argued about.

- [Instruction] Prefer tasks that share one small prerequisite over a chain in which each task waits for the previous one.
  - [Why] The critical path sets the earliest finish, and a chain makes every task part of it.

- [Instruction] Assign independent tasks separate files or modules. Adjust their scope if two tasks would edit the same file.
  - [Why] Workers editing the same file must coordinate their changes or risk conflicts.

## Categories and priority

- [Instruction] Give every task exactly one category from this list: `Task` (default), `Feature`, `Spike`, `Debt`, `Refactor`, `Scout`, `Harness`, `Side`, `Reminder`.
  - [Why] One shared list keeps the categories other skills filter on identical in every tool and file.

- [Instruction] Give every `[Scout]`, `[Harness]` and `[Side]` task subject a priority mark right after its category.
  - [Why] I triage by impact, `[Important]` first, and the mark lets me do that without opening each entry.

  - [Example] `[Important]` when code behavior is wrong or unguarded.

  - [Example] `[Recommended]` when a doc, code comment or PR text is outdated or wrong, or a test is missing or flaky.

  - [Example] `[Nit]` when behavior is unchanged and nothing is outdated: structure, naming, duplication, readability, or wording that could read better.

- [Instruction] Before classifying or routing a discovery or settling an approved Scout, read [discovery routing](references/routing-discoveries.md).
  - [Why] The discovery type decides who approves the fix and where it belongs.
