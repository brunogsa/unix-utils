---
name: read-plan-tasks
description: "Read tasks, dependencies, PR groupings, and planned tests from an existing implementation plan. Validate its dependency graphs and PR projection. Returns text on stdout without editing the plan."
---

# Read plan tasks

Run the [public document extractor](../../scripts/extract-public-document.py) on the plan. Save stdout to a fresh scratchpad copy and stop on failure. Interview examples can contain task headings.

Run `../../scripts/read-plan-tasks.py` relative to this skill with the requested operation and public copy. Pass each path as a separate shell argument so names can contain spaces.

Return the script's stdout and exit status to the caller.

| Invocation | Result |
|---|---|
| `pr-breakdown PLAN` | Tab-separated PR entries including task IDs, dependencies, and branch. |
| `pr-tasks PLAN PR-N` | Task IDs belonging to the selected PR. |
| `task-dependencies PLAN` | Rows showing which task depends on which other task. |
| `planned-tests PLAN N` | Tests assigned to task N using the plan's test design. |
| `design-tests PLAN` | Tab-separated test title, file, criterion ID, and task tag. |
| `section PLAN MARKER HEADING-PATTERN` | Matching Markdown section, respecting fenced code blocks. |
| `validate PLAN` | Check the task and PR graphs and verify that PR dependencies reflect task dependencies. |
| `validate-tasks PLAN`, `validate-prs PLAN`, `validate-projection PLAN` | Run only the requested structural check. |

The parser reads `### N.` task entries under `## Task Breakdown` in the plan's literal `# Appendix` section.

Each `### PR-N.` entry lists task links under `**Tasks**:`. The PR breakdown reports only parent PRs from `**Dependencies**:`. Task links there are gates.

Pass along the parser's messages and failure status. Run `validate PLAN` first if the caller needs to tell whether the plan is invalid or the selection is simply empty.
