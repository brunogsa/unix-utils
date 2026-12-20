# Direct-coder lane - §4.0's non-TDD dispatch

Loaded whenever §4.0's extractor call returns empty stdout for a task: no test to write, so `direct-coder` replaces `tdd-green-coder` as this task's subagent.

## Context contract

**Push** - embed a `Change`/`Files`/`Verification`/`Optional` block verbatim, using `direct-coder.md`'s Inputs field names; the subagent pulls nothing from CWD.

- **Change**: the task's heading, description, and acceptance criteria, in the plan's own words - enough detail to apply with no test to write against.
- **Files**: the task's **Files (logical order)** list, same starting-set rule as §4.1.
- **Verification**: same rule as §4.1 - task-scoped commands only, when the plan names any; omit when it names none.
- Read Files, Verification, and acceptance criteria from the task's `### N.` entry under the appendix `## Task Breakdown`, same as §4.1.
- **Optional**: the same `references:` / `base:` / `<run-label>` fields as §4.1.
- State in the dispatch prompt when a code task's planned tests are N/A and no test runner exists for its files, so `direct-coder` can apply its no-runner exception instead of bouncing.
  - The batch-end package lists the stand-in verification it reports under Deviations.

Everything else is baked into `direct-coder.md`. Don't re-push any of it.

## Report back

`~/.claude/agents/direct-coder.md` authors the report's full shape - `Status`, `Commits`, `Changes`, `Verification`, `Needs-TDD`, `Deviations`, `Scouts`, `Blocked on`.

A report carrying **Needs-TDD** re-dispatches that named part through §4.1's tdd-green-coder lane, same task, same `<run-label>`. `direct-coder.md`'s Boundaries carve non-code artifacts out of the bounce entirely, so a
`Needs-TDD` here always names a genuine, code-only falsifiable input the extractor's empty stdout missed - not a doc, spec, or plan edit.
