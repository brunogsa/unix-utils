# Select findings for automatic review

- `--auto` - never prompt; the AI judge rules every finding the developer would otherwise mark, and each ends `APPLIED`, `SKIPPED (<reason>)` or `INVALID`, with the AI judge as decider.

  - A valid finding the judge declines reads `SKIPPED (<why the judge declined it>)` with its evidence below, never `INVALID`.

  - A finding the judge cannot decide reads `SKIPPED (<why the judge could not decide>)` with its evidence below.

  - With an explicit list a caller passed, the judge rules only what would otherwise prompt, an ambiguity §2 would ask about; every other listed finding is applied as listed.

  - With `--marked-in`, read the heading marks as the selection. Use the judge for notes, questions and other ambiguities under the [mark grammar](mark-grammar.md).

## Required planned tests

When quality-gate supplies `quality-gate required planned-test IDs: <ids>` in-session, match the full verdict-path and heading ID pairs to its explicit selection and the canonical planned-test dispatch list.

- Apply each matched planned test as written, even if the heading has a conflicting mark. Keep the usual proof rules and the rule that skips tests of prose.

- On success, preserve a conflicting mark as evidence. Omit it from `developer_note` and the `APPLIED` line. On failure, keep the heading mark unchanged.
