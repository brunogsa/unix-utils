---
name: plan-authoring-standards
description: "Supply the plan template, task and PR breakdown grammar, decision-log rules and clarify-task shape for drafting or editing an implementation plan."
user-invocable: false
instructions-budget: 1
---

# Plan authoring standards

Accept the objective, feature slug and optional spec. Return the [plan template](assets/plan-template.md), [writing rules](references/plan-writing.md), [task and PR breakdown format](references/plan-tasks-and-appendix.md), and [task details and decisions](references/plan-task-details-and-decisions.md). For a clarify-task request, return the full heading, body, task details and dependent-task links.

For a `tdd-mode: top-down` plan, also return the [top-down layers rules](references/plan-top-down-layers.md). The writer or editor owns the checkout document.

Use the [design-docs](../design-docs/SKILL.md) living-document conventions for location, language, naming, appendix structure and lifetime.

The public command `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-authoring-template.py plan` returns the template path for callers that need its canonical headings. Use [task-breakdown](../task-breakdown/SKILL.md) for commit-sized work, dependencies, and ordering; mirror that order in the PR breakdown.

## Plan without a spec

Write `N/A - plan-only run` on the `Spec:` line. Put each task's acceptance criteria in its own Task Details entry so its test requirements can still be reviewed.

Use [test-driven-development](../test-driven-development/SKILL.md) by default. A task can opt out with `**Tests (planned)**: N/A - <reason>`. Keep the tasklist and plan status aligned using [plan-status-markers](../plan-status-markers/SKILL.md) and record deviations after each task. Under implement, the live tasklist tracks parent tasks and each worker keeps its own substep checklist.

Load the test discipline before implementing each task. Inline execution tracks both parent tasks and their substeps in the tasklist. A plan-only review judges each task's acceptance criteria against its planned tests.

- [Instruction] Assign every planned test to a concrete task.
  - [Why] The implementation worker receives exactly the test obligations it owns.

- [Instruction] Write every criterion entry in the shared shape of the plan template, under a `### UTAC-n` or `### DTAC-n` title heading with its scenario in a collapsed `<details>` block.
  - [Why] A UTAC copied from the spec keeps its title and scenario verbatim, so spec and plan entries stay comparable.

- [Instruction] Add an `**Automated tests**` tree to each entry: the file, then `it("title"); // T<n>` leaves.
  - [Why] Only the plan carries this tree, so a test obligation traces to its criterion.

- [Instruction] End each entry with a `**Proofs**` tree whose leaves read "(step N of 7)" plus a one-line why.
  - [Why] The step and why let a reviewer judge the proof without opening it.

- [Instruction] Take the criterion id and entry patterns from `scripts/plan_tasks/criterion_grammar.py`, never restate them in prose.
  - [Why] The grammar module is the single source, so a copy here would drift from the gate.

- [Instruction] Leave Test Design, Verification and Verification per TAC out of the plan, and put the prod-check answer in the Executive Summary line `Prod check after deploy: yes|no`.
  - [Why] The criterion trees and that line now hold what those sections held.

- [Instruction] Write Task Breakdown merged with Task Details under `# Appendix`.
  - [Why] One entry per task replaces two sections that described the same task.

- [Instruction] List each PR's tasks as `[Task N]` shortcut links, and give it a `**Covers**:` line.
  - [Why] Readers of the body reach a task in one click.

- [Instruction] Keep Technical Facts to at most 256 words.
  - [Why] The cap keeps it a newcomer's map.
