# Select findings for automatic review

- With `--auto`, never prompt. The AI judge decides each finding the developer would otherwise mark. Record `APPLIED`, `SKIPPED (<reason>)` or `INVALID` with the AI judge as decider.

  - A valid finding the judge declines reads `SKIPPED (<why the judge declined it>)` with its evidence below, never `INVALID`.

  - A finding the judge cannot decide reads `SKIPPED (<why the judge could not decide>)` with its evidence below.

  - For a caller's explicit list, the judge decides only ambiguities that require a question in §2. Apply all other findings as listed.

  - With `--marked-in`, read the heading marks as the selection. Use the judge for notes, questions and other ambiguities under the [mark grammar](mark-grammar.md).

## Required planned tests

When quality-gate supplies `quality-gate required planned-test IDs: <ids>` in-session, match each full verdict path and heading ID against both its explicit selection and the canonical planned-test dispatch list.

- Apply each matched planned test as written, even if the heading has a conflicting mark. Keep the usual proof rules and the rule that skips tests of prose.

- On success, preserve a conflicting mark as evidence. Omit it from `developer_note` and the `APPLIED` line. On failure, keep the heading mark unchanged.
