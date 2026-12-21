---
name: plan-standards
description: "Supply the plan template, task and PR breakdown grammar, decision-log rules and clarify-task shape for drafting or editing an implementation plan."
user-invocable: false
instructions-budget: 1
---

# Plan standards

Accept the objective, feature slug and optional spec.

Return the [plan template](assets/plan-template.md), [writing rules](references/plan-writing.md), [task and PR breakdown format](references/plan-tasks-and-appendix.md), and [task details and decisions](references/plan-task-details-and-decisions.md).

For a clarify-task request, return the full heading, body, task details and dependent-task links.

The writer or editor manages the plan in the checkout. Follow [testable-acceptance-criteria](../testable-acceptance-criteria/SKILL.md) for the shared criterion format, with or without a spec.

Use peer headings `## AS-IS` and `## TO-BE`. Under TO-BE, use `### Architecture`, `### Interfaces & Boundaries`, and `### General Flow`, in that order.

In AS-IS and the three TO-BE subsections, show relationships, steps and branches in diagrams. Use prose only to explain what the diagrams leave unclear.

Apply the [word limits and diagram conventions](references/plan-writing.md#diagram-conventions) independently to each of the four sections.

Before plan approval, use the [design comparison](references/plan-writing.md#design-comparison) to evaluate alternatives and check module boundaries.

Use the [design-docs](../design-docs/SKILL.md) living-document conventions for location, language, naming, appendix structure and lifetime.

Place Threat Model in the appendix as a collapsed security checklist for the executing agent. Keep unmitigated threats in visible Open Questions for approval.

Run `~/unix-utils/configs/agents-cli/scripts/get-authoring-template.py plan` to get the template path. Read the template for its canonical headings.

Use [task-breakdown](../task-breakdown/SKILL.md) for commit-sized work, dependencies and ordering. Follow the same order in the PR breakdown.

## Plan without a spec

Write `N/A - plan-only run` on the `Spec:` line. Include each task's acceptance criteria in its appendix entry so reviewers can check its test requirements.

Use [test-driven-development](../test-driven-development/SKILL.md) by default. A task can opt out with `**Tests (planned)**: N/A - <reason>`.

Keep the tasklist and plan status aligned using [task-status-markers](../task-status-markers/SKILL.md) and record deviations after each task.

During `implement`, track parent tasks in the live tasklist. Each worker keeps its own substep checklist.

Load the test discipline before implementing each task. During inline execution, track both parent tasks and substeps in the tasklist. For plan-only reviews, compare each task's acceptance criteria with its planned tests.

- [Instruction] Assign every planned test to a concrete task.
  - [Why] Each worker can see exactly which tests to write for its task.
