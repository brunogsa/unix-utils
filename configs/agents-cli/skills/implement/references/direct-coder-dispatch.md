# Direct-coder lane - §4.0's non-TDD dispatch

When the command in §4.0 prints nothing to stdout, switch from `tdd-green-coder` to `direct-coder` because the task has no test to write.

## Context contract

Embed the `Change`/`Files`/`Verification`/`Optional` block verbatim using the Inputs field names in `direct-coder.md`. The subagent reads no inputs from CWD.

- **Change**. Copy the task's heading, description and acceptance criteria verbatim. Include enough detail to apply the change without a test.
- **Files**: the task's **Files (logical order)** list, same starting-set rule as §4.1.
- **Verification**. Include only task-scoped commands per §4.1. Omit this field if the plan names none.
- Read Files, Verification, and acceptance criteria from the task's `### N.` entry under the appendix `## Task Breakdown`, same as §4.1.
- **Optional**: the same `references:` / `base:` / `<run-label>` fields as §4.1.
- If planned tests are N/A for a code task and its files lack a test runner, say so in the prompt so `direct-coder` can apply its no-runner exception.
  - The batch-end package lists the alternative verification the coder reports under Deviations.

Leave all other instructions in `direct-coder.md`. Never repeat them in the prompt.

## Report back

`~/.claude/agents/direct-coder.md` defines the report fields `Status`, `Commits`, `Changes`, `Verification`, `Needs-TDD`, `Deviations`, `Scouts` and `Blocked on`.

When the report includes **Needs-TDD**, re-dispatch the named part through §4.1's tdd-green-coder lane. Keep the same task and `<run-label>`.

The Boundaries in `direct-coder.md` exclude non-code edits, including docs, specs and plans. `Needs-TDD` identifies a code input whose behavior changes, which the test extraction command missed.
