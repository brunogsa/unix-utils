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
