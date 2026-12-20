# Plan task details and decision logs

Read alongside `plan-tasks-and-appendix.md` when writing task entries or decision logs.

## Task fields

Use the template's `### N.` heading for each task under the appendix's Task Breakdown section.

Field placement:

- **Testable Acceptance criteria** states what "done" looks like for this task. **Verification** names the command or test that proves it works.

- **Files (logical order)** gives the subagent a starting set so it can skip re-discovery. Keep it accurate, even though execution may touch other files.

Omit `**Tests (planned)**:` except when recording an N/A reason for tests covered elsewhere, prose-only work, a Clarify task, or a Gate task. Put the reason in that task's entry.

A task whose deliverable is prose or markdown (a prompt file, a markdown template, a doc) gets `**Tests (planned)**: N/A - prose deliverable, no test`, never a planned test.

- Why: the [dispatch rules](../../dispatch-and-verify-agents/SKILL.md) exclude prose from TDD, so the criterion-to-test gate would demand a test the workflow cannot write.

- A script the same task ships is still tested; only the prose part gets the N/A line.

A plan-only run carries each task's acceptance criteria inline in its task entry because there is no spec to cite.

`Commits (sketch, minimum)` is a floor - nontrivial drift fixes, scout findings, refactor sub-steps, review follow-ups become extra commits, each tagged `[Drift]`/`[Scout]`/`[Refactor]`.

## Decision logs

Both the Functional Decisions (spec) and Technical Decisions (plan) logs live in the Appendix, chronological, editable until the user approves and signals execution start.

At that point, insert the divider line already present in the template and switch to append-only: entries above stay frozen, revisions become new entries appended below with `**Supersedes:**` references rather than in-place edits.

Each decision is its own collapsed `<details>`, with the summary carrying a one-line gist of the choice.

`__Chose__`: approach taken. `__because__`: the reason. `__Discarded__`: the alternative plus why it lost. `__Supersedes__`: first ~60 chars of the prior entry replaced.

For Technical Decisions, keep each entry within 256 rendered words across all formats. Record the context, options actually considered and their trade-offs, the choice and its rationale, and its consequences. Include the chosen option among the options compared. When only one option is feasible, record the reason. Link to the entry from the chosen design in TO-BE.
