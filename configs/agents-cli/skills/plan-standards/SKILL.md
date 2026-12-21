---
name: plan-standards
description: "Supply the plan template, task and PR breakdown grammar, decision-log rules and clarify-task shape for drafting or editing an implementation plan."
user-invocable: false
instructions-budget: 1
---

# Plan standards

Accept the objective, feature slug and optional spec.

For a full draft, use the [plan template](assets/plan-template.md) and all three guides. For focused work, follow the guides for the sections you touch.

- Use [writing rules and limits](references/plan-writing.md) for the plan body, diagrams and overall structure.

- Use the [task and PR breakdown format](references/plan-tasks-and-appendix.md) for criterion tests, tasks and PRs.

- Consult [task details and decisions](references/plan-task-details-and-decisions.md) for task fields, test exceptions and decision logs.

When the caller asks for a Clarify task, return the full heading, body, task details and links to the tasks that depend on the answer.

The writer or editor manages the plan in the checkout. Follow [testable-acceptance-criteria](../testable-acceptance-criteria/SKILL.md) for the shared criterion format, with or without a spec.

Follow [design-docs](../design-docs/SKILL.md) for where to keep the plan, which language and filename to use, and how to organize the appendix.

See [doc-standards](../doc-standards/SKILL.md) for page limits.

See [word limits and diagram conventions](references/plan-writing.md#diagram-conventions) for AS-IS and the three TO-BE subsections.

Before plan approval, use the [design comparison](references/plan-writing.md#design-comparison) to evaluate alternatives and check module boundaries.

Use [task-breakdown](../task-breakdown/SKILL.md) for commit-sized work, dependencies and ordering. Follow the same order in the PR breakdown.

For a plan without a spec, use [test-driven-development](../test-driven-development/SKILL.md) by default. A task can opt out with `**Tests (planned)**: N/A - <reason>`.

For a plan without a spec, use [task-status-markers](../task-status-markers/SKILL.md) to keep the tasklist and plan aligned. Record deviations after each task.

Put `## AS-IS` and `## TO-BE` at the same level. Under TO-BE, use `### Architecture`, `### Interfaces & Boundaries`, and `### General Flow`, in that order.

In AS-IS and the three TO-BE subsections, show relationships, steps and branches in diagrams. Use prose only to explain what the diagrams leave unclear.

Apply the word limits and diagram conventions independently to each of the four sections.

Put Threat Model in the appendix as a collapsed security checklist for the agent doing the work. Keep threats without mitigations visible in Open Questions for approval.

Run `~/unix-utils/configs/agents-cli/scripts/get-authoring-template.py plan` to get the template path. Read the template for its canonical headings.

## Plan without a spec

Write `N/A - plan-only run` on the `Spec:` line. Include each task's acceptance criteria in its appendix entry so reviewers can check its test requirements.

During `implement`, track parent tasks in the live tasklist. Each worker keeps its own substep checklist.

Load the testing rules before implementing each task. When you do the work yourself, track both parent tasks and substeps in the tasklist.

When reviewing a plan without a spec, compare each task's acceptance criteria with its planned tests.

- [Instruction] Assign every planned test to a concrete task.
  - [Why] Each worker can see exactly which tests to write for its task.
