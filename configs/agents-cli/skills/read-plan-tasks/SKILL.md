---
name: read-plan-tasks
description: "Read tasks, dependencies, PR groupings, and planned tests from an existing implementation plan. Validate its dependency graphs and PR projection. Returns text on stdout without editing the plan."
---

# Read plan tasks

Pass the requested operation and original plan path to the public script
`../../scripts/read-plan-tasks.py` relative to this skill. Return its stdout and exit status to the caller.
Keep paths as separate shell arguments so a plan name can contain spaces.

| Invocation | Result |
|---|---|
| `pr-breakdown PLAN` | Tab-separated PR entries including task IDs, dependencies, and branch. |
| `pr-tasks PLAN PR-N` | Task IDs belonging to the selected PR. |
| `task-dependencies PLAN` | Directed task dependency rows. |
| `planned-tests PLAN N` | Tests assigned to task N using the plan's test design. |
| `design-tests PLAN` | Tab-separated test title, file, criterion ID, and task tag. |
| `section PLAN MARKER HEADING-PATTERN` | Matching Markdown section, respecting fenced code blocks. |
| `validate PLAN` | Validate the task graph, PR graph, and projection of task dependencies onto PRs. |
| `validate-tasks PLAN`, `validate-prs PLAN`, `validate-projection PLAN` | Run only the requested structural check. |

The parser reads `### N.` task entries under `## Task Breakdown` in the plan's literal `# Appendix` section.
It reads each PR's tasks from the `**Tasks**:` line of its `### PR-N.` entry. Each `[Task N]` link resolves to the corresponding task heading.

Propagate parser diagnostics and failure status. Run `validate PLAN` first when the caller must distinguish an invalid plan from a valid empty selection.
