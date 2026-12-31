# Checking a derived Verification command

For an eligible [temporary regression check](../../test-driven-development/SKILL.md), pass the writer's reproducer, reason and declared inputs to the independent verifier. Require approval before GREEN.

For permanent tests with no task command, check the [writer's Load check](../../../agents/tdd-test-writer.md#report-format) before RED.

1. Confirm the cited file declares the runner. Check the actual load results against [TDD case selection](../../test-driven-development/SKILL.md).
2. If either check fails, correct the plan and re-dispatch the writer with the corrected command and source. Hold RED until both checks pass.
3. Pass the verified command, source and case IDs as Verification to both RED and GREEN.
