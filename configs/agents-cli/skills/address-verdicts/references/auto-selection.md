# Select findings for automatic review

With `--auto`, never prompt. The fresh selection judge decides each finding the developer would otherwise mark. Wait until after §4.1 to record outcomes with the AI judge as decider.

- If the judge declines a valid finding, record `SKIPPED (<why the judge declined it>)` with the evidence below. Never mark it `INVALID`.

- If the judge cannot decide, record `SKIPPED (<why the judge could not decide>)` with the evidence below.

- For explicit lists, resolve only §2 ambiguities during selection. Apply the other findings as listed. The §4.1 judge still checks every fix.

- With `--marked-in`, use the [heading marks](../../../formats/ai-marker.md#finding-headings) to select findings. Ask the judge to resolve notes, questions and other ambiguities under the [selection rules](../SKILL.md#verdict-selection-and-reopening).

## Required planned tests

When quality-gate supplies `quality-gate required planned-test IDs: <ids>` in-session, match each full verdict path and heading ID against both its explicit selection and the canonical planned-test dispatch list.

- Apply each matched planned test as written, even if the heading has a conflicting mark. Keep the usual proof rules and the rule that skips tests of prose.

- On success, preserve a conflicting mark as evidence. Omit it from `developer_note` and the `APPLIED` line. On failure, keep the heading mark unchanged.
