# Plan task details and decision logs

Read alongside `plan-tasks-and-appendix.md` when writing task entries or decision logs.

## Task fields

Use the template's `### N.` heading for each task under the appendix's Task Breakdown section.

Field placement:

- **Testable Acceptance criteria** states what "done" looks like for this task. **Verification** names the command or test that proves it works.

- **Files (logical order)** tells the subagent where to start. Keep this list accurate even if the task may touch other files.

Omit `**Tests (planned)**:` except when recording an N/A reason for tests covered elsewhere, prose-only work, a Clarify task, or a Gate task. Put the reason in that task's entry.

A task whose deliverable is prose or markdown (a prompt file, a markdown template, a doc) gets `**Tests (planned)**: N/A - prose deliverable, no test`, never a planned test.

- The [dispatch rules](../../dispatch-and-verify-agents/SKILL.md) exclude prose from TDD. Without the N/A entry, the criterion-to-test check would require a test the workflow cannot write.

- If the task also delivers a script, test it. Only the prose gets the N/A line.

A plan-only run carries each task's acceptance criteria inline in its task entry because there is no spec to cite.

`Commits (sketch, minimum)` gives the minimum number of commits. Nontrivial drift fixes, Scout findings, refactor sub-steps and review follow-ups require extra commits tagged `[Drift]`, `[Scout]` or `[Refactor]`.

## Decision logs

Keep Functional Decisions in the spec's Appendix and Technical Decisions in the plan's Appendix. Order entries chronologically. Allow edits until the user approves and signals execution start.

Then insert the template's divider and switch to append-only. Freeze entries above the divider. Append revisions below it with `**Supersedes:**` references.

Give each decision its own collapsed `<details>` block. Summarize the choice in one line.

`__Chose__`: approach taken. `__because__`: the reason. `__Discarded__`: the alternative plus why it lost. `__Supersedes__`: first ~60 chars of the prior entry replaced.

Limit each Technical Decisions entry to 256 rendered words across all formats. Record the context, options considered, trade-offs, choice, rationale and consequences.
Include the chosen option in the comparison. If only one option is feasible, record why. Link to the entry from the chosen design in TO-BE.
