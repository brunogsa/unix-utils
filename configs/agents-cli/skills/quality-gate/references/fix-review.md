# Final validation and fix verification handoff

Pass `quality-gate-run-dir: <RUN_DIR>` to `/address-verdicts` with `review.json`, the independent expected assignment path, identity and ruling evidence paths, edit policy and saved decision. Preserve the reviewed SHA.

Validate expected inputs and measured revision independently at each [handoff](../../dispatch-and-verify-agents/SKILL.md).

Resume focused checks on repairs and affected callers with the same history. Require explicit closure evidence and current approvals. Return corrective commits, actions, open IDs and checks in the ledger. Reconcile missing or contradictory results before proceeding.

Report `failed` for unresolved fixes, `passed` or `corrected` for verified batches and `fix verification: not applicable` without commits. Preserve original and corrective SHAs and reasons. Missing verification of commits fails.

Set `Publication gate` to `held (<reason>)` unless the review passes, every committed repair verifies and [final validation](shared-validation.md#final-commit) passes on final HEAD. Otherwise report `clear`. Check authority and PR state separately.

File returned Scouts in the session TaskList and report IDs separately. Keep them outside the verdict and the closed Scout leg.
