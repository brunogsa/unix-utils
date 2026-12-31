# Checking a derived Verification command

For an eligible [temporary regression check](../../test-driven-development/SKILL.md), pass the writer's reproducer, reason and declared inputs to the independent verifier. Require approval before GREEN.

For permanent tests with no task command, check the [writer's Load check](../../../agents/tdd-test-writer.md#report-format) before RED.

1. Verify the declared runner and every assigned ID against [TDD case selection](../../test-driven-development/SKILL.md). Require load results only for additions. Derive RED from all assigned IDs.
2. If either check fails, correct the plan and re-dispatch the writer with the corrected command and source. Hold RED until both checks pass.
3. Give RED the verified command, source and complete assignment. Pass the accepted selection and its source to GREEN.
