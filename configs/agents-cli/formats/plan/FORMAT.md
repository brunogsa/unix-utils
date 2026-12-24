# Plan format

The [plan template](assets/plan-template.md) defines the headings. The plan records decisions from the [solution brief](../interview-brief.md#solution-brief).

Use the [milestone split format](../milestone-split.md) when a spec or plan exceeds a cap.

Follow [sources in specs and plans](../document-sources.md). Carry the necessary context into the plan, including appendix sections that copied criteria link to. Preserve their anchors. Keep the [local interview record](../document-sources.md#local-interview-record) last.

- Use [writing rules and limits](references/plan-writing.md) for the plan body, diagrams and overall structure.

- Use the [task and PR breakdown format](references/plan-tasks-and-appendix.md) for criterion tests, tasks and PRs.

- Consult [task details and decisions](references/plan-task-details-and-decisions.md) for task fields, test exceptions and decision logs.

Plans with and without a spec share the [acceptance criterion format](../tac.md).

See [word limits and diagram conventions](references/plan-writing.md#diagram-conventions) for AS-IS and the three TO-BE subsections.

The [design comparison](references/plan-writing.md#design-comparison) records alternatives and module boundaries.

Extend the [task entry](../task.md) using the implementation template or the rules for [Clarify](references/plan-tasks-and-appendix.md#clarify-task) and [Gate](references/plan-tasks-and-appendix.md#gate-task).

The PR breakdown follows task dependency order. A task can opt out of tests with `**Tests (planned)**: N/A - <reason>`.

Put `## AS-IS` and `## TO-BE` at the same level. Under TO-BE, use `### Architecture`, `### Interfaces & Boundaries`, and `### General Flow`, in that order.

In AS-IS and the three TO-BE subsections, show relationships, steps and branches in diagrams. Use prose only to explain what the diagrams leave unclear.

Apply the word limits and diagram conventions independently to each of the four sections.

Put Threat Model in the appendix as a collapsed security checklist. Keep threats without mitigations visible in Open Questions for approval.

## PR dependency diagram

In a multi-PR plan, show the dependency rounds in a Mermaid flowchart before the PR entries. For one PR, use the same entry fields and omit the diagram.

- Put all independent PRs in round 1, including isolated PRs. Each remaining PR belongs one round after its latest prerequisite in `**Dependencies**:`.

- Give each round a subgraph such as `subgraph R1["Round 1 · 2 PRs"]`. Use `PR1`, `PR2` and so on as node IDs. Keep the PR number visible.

- Draw an arrow `PR1 --> PR2` for each PR prerequisite listed by PR-2 in `**Dependencies**:`. Use only these edges. Round membership adds no execution barrier or issue tracker dependency.

- When splitting a large graph, repeat prerequisites in their original round. Keep the total PR count for that round in every diagram and show every PR and dependency across the diagrams.

## Task dependency diagram

If no task depends on another, write `N/A - no task dependencies`. Otherwise open with a Mermaid flowchart showing every task.

- Put each PR's `**Tasks**:` in a Mermaid `subgraph` labeled with its number and a short title. Use the same grouping for a one-PR plan.

- Label each `[Gate]` and `[Clarify]` task by type and place it outside the PR groups.

- Draw each `**Dependencies**:` arrow from the prerequisite task to the task that needs it, even across PRs. Keep the graph acyclic.

- When splitting a large graph, repeat prerequisites inside their original PR groups where applicable. Keep the separate PR dependency diagram in PR Breakdown.

## Plan without a spec

Write `N/A - plan-only run` on the `Spec:` line. Include each task's acceptance criteria in its appendix entry so reviewers can check its test requirements.

Every planned test belongs to a concrete task.
