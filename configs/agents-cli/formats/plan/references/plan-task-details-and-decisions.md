# Plan task details and decision logs

Read alongside the [task and PR guide](plan-tasks-and-appendix.md) when writing task entries or decision logs.

## Task fields

Use the template's `### N.` heading for each task under the appendix's Task Breakdown section.

Use these fields to explain what to verify and where to start.

- **Testable Acceptance criteria** states what "done" looks like for this task. **Verification** lists the checks and expected outcomes in bullets, with optional sub-bullets.

- **Resource estimate** gives the peak CPU workers and memory in MiB for one task. Name any exclusive test environment and the check that needs it.
  - Use `none` when checks can run independently.

  Estimate from similar work. For example, two checkouts can run unit tests together but need separate turns against the same integration database. A container alone doesn't imply a shared resource.

- **Files (logical order)** lists files in reading order. Keep this list accurate even if the task may touch other files.

Omit `**Tests (planned)**:` except when recording an N/A reason for tests covered elsewhere, prose-only work, a Clarify task, or a Gate task. Put the reason in that task's entry.

A task whose deliverable is prose or markdown (a prompt file, a markdown template, a doc) gets `**Tests (planned)**: N/A - prose deliverable, no test`, never a planned test.

If the task also delivers a script, test it. Only the prose gets the N/A line.

When there is no spec to cite, include each task's acceptance criteria in the task entry itself.

`Commits (sketch, minimum)` gives the minimum number of commits. Nontrivial drift fixes, Scout findings, refactor sub-steps and review follow-ups require extra commits tagged `[Drift]`, `[Scout]` or `[Refactor]`.

## Decision logs

Use the [decision log](../../decision-log.md) under `## Technical Decisions` in the plan appendix. Insert the divider when the user approves the plan and says to start work.

Limit each Technical Decisions entry to 256 rendered words across all formats. Record the context, options considered, trade-offs, choice, rationale and consequences.

Include the chosen option in the comparison. If only one option is feasible, record why. Link to the entry from the chosen design in TO-BE.
