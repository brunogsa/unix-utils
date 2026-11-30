# Plan Task Details and decision logs

Read alongside `plan-tasks-and-appendix.md` when writing the Task Details or Decision logs sections.

## Task Details section

Lives in the Appendix, one `<details>` entry per task, in the template's shape. Never a `### N.` heading inside Task Details - the task's identity lives in the body's Task Breakdown entry; Task Details is keyed by its `Task N - ` summary line only.

Field placement:

- **Testable Acceptance criteria** (what "done" looks like for this task) and **Verification** (the command or test that proves it works) live only in Task Details, never in the body entry.

- **Files (logical order)** lives only in Task Details - it grounds the subagent's starting set, skipping re-discovery; keep it accurate, though the subagent may touch more.

- Title, **Depends on**, **Brief Description**, and **Commits (sketch, minimum)** live only in the body's Task Breakdown entry.

Adding a task writes both entries - a task with only one is incomplete.

**Tests (planned)**: dropped everywhere except one opt-out - when a task's tests are fully covered elsewhere, state `**Tests (planned)**: N/A - <reason>` inside that task's body entry.

A task whose deliverable is prose or markdown (a prompt file, a markdown template, a doc) gets `**Tests (planned)**: N/A - prose deliverable, no test`, never a planned test.

- Why: the global AGENTS.md forbids routing a document or prose edit through TDD, so a test planned over one can never be written and the AC-to-test gate would demand the impossible.

- A script the same task ships is still tested; only the prose part gets the N/A line.

A plan-only run (no spec) carries each task's acceptance criteria inline in Task Details, since there's no spec AC to point back to.

`Commits (sketch, minimum)` is a floor - drift fixes, scout findings, refactor sub-steps, `/auto-review` follow-ups become extra commits, each tagged `[Drift]`/`[Scout]`/`[Refactor]`.

## Decision logs

Both the Functional Decisions (spec) and Technical Decisions (plan) logs live in the Appendix, chronological, editable until the user approves and signals execution start.

At that point, insert the divider line already present in the template and switch to append-only: entries above stay frozen, revisions become new entries appended below with `**Supersedes:**` references rather than in-place edits.

Each decision is its own collapsed `<details>`, with the summary carrying a one-line gist of the choice.

`__Chose__`: approach taken. `__because__`: the reason. `__Discarded__`: the alternative plus why it lost. `__Supersedes__`: first ~60 chars of the prior entry replaced.
