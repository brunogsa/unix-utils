# Plan format

Start with the objective, feature slug and optional spec. Use the [solution brief](../brief.md#solution-brief) for decisions from the interview.

For a full draft, use the [plan template](assets/plan-template.md) and all three guides. For focused work, follow the guides for the sections you touch.

- Use [writing rules and limits](references/plan-writing.md) for the plan body, diagrams and overall structure.

- Use the [task and PR breakdown format](references/plan-tasks-and-appendix.md) for criterion tests, tasks and PRs.

- Consult [task details and decisions](references/plan-task-details-and-decisions.md) for task fields, test exceptions and decision logs.

When the caller asks for a Clarify task, return the full heading, body, task details and links to the tasks that depend on the answer.

The writer or editor manages the plan in the checkout. Follow [testable acceptance criteria](../tac.md) for the shared criterion format, with or without a spec.

Follow [design-docs](../../skills/design-docs/SKILL.md) for the plan’s location, language and filename. Use the [appendix rules](../../skills/doc-sections-standards/SKILL.md#appendix) for supporting material.

See the [page limits](../../skills/doc-standards/SKILL.md#document-length-and-sections) for the main text and appendix.

See [word limits and diagram conventions](references/plan-writing.md#diagram-conventions) for AS-IS and the three TO-BE subsections.

Before plan approval, use the [design comparison](references/plan-writing.md#design-comparison) to evaluate alternatives and check module boundaries.

Extend the [task entry](../task.md) using the implementation template or the rules for [Clarify](references/plan-tasks-and-appendix.md#clarify-task) and [Gate](references/plan-tasks-and-appendix.md#gate-task).

Use [task-breakdown](../../skills/task-breakdown/SKILL.md) for commit-sized work, dependencies and ordering. Follow the same order in the PR breakdown.

For a plan without a spec, use [test-driven-development](../../skills/test-driven-development/SKILL.md) by default. A task can opt out with `**Tests (planned)**: N/A - <reason>`.

Put `## AS-IS` and `## TO-BE` at the same level. Under TO-BE, use `### Architecture`, `### Interfaces & Boundaries`, and `### General Flow`, in that order.

In AS-IS and the three TO-BE subsections, show relationships, steps and branches in diagrams. Use prose only to explain what the diagrams leave unclear.

Apply the word limits and diagram conventions independently to each of the four sections.

Put Threat Model in the appendix as a collapsed security checklist for the agent doing the work. Keep threats without mitigations visible in Open Questions for approval.

Run `~/unix-utils/configs/agents-cli/scripts/get-authoring-template.py plan` to get the template path. Read the template for its canonical headings.

## Plan without a spec

Write `N/A - plan-only run` on the `Spec:` line. Include each task's acceptance criteria in its appendix entry so reviewers can check its test requirements.

When reviewing a plan without a spec, compare each task's acceptance criteria with its planned tests.

Assign every planned test to a concrete task.

Each worker can see exactly which tests to write for its task.
