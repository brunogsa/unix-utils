# Final validation and fix verification handoff

Pass `quality-gate-run-dir: <RUN_DIR>` to `/address-verdicts` with `review.json`, the independent expected assignment path, identity and ruling evidence paths, edit policy and saved decision. Preserve the reviewed SHA.

Validate expected inputs and measured revision independently at each [handoff](../../dispatch-and-verify-agent/SKILL.md).

Before handoff, follow [repair checks](shared-validation.md#repair-checks). Give [/address-verdicts](../../address-verdicts/SKILL.md) the complete authorized selection once. Require the updated plan and current evidence per original ID for each executable repair check, including corrections.

Group IDs within a batch only when evidence proves a common cause and one repair covers all sites under compatible routing and permissions.

Keep distinct causes separate even in one file. Require separate authorization for inherited patches and keep them apart from branch repairs.

Carry each ID's aliases, prior evidence, ruling, authorization, expected result and checks. Require independent verification and ledger outcomes per ID, including partial failures. Close each ID only on its own proof.

Resume [repair rounds](re-review.md#repair-rounds) in the same history. Verify each applied fix, including earlier minor selections and incidental repairs. Record confirmed suggestions addressed by authorized work in `focus.applied_advisories`.

Require explicit closure evidence and current approvals. The record grants no additional repair authority. Return corrective commits, actions, open IDs and checks in the ledger. Reconcile missing or contradictory results before proceeding.

Report `failed` for unresolved fixes, `passed` or `corrected` for verified batches and `fix verification: not applicable` without commits. Preserve original and corrective SHAs and reasons. Missing verification of commits fails.

Report `Publication gate: clear` when review passes, every committed repair verifies and [final validation](shared-validation.md#final-commit) passes on final HEAD. Otherwise report `held (<reason>)` unless the [draft PR exception](shared-validation.md#draft-pr-exception) applies. Check authority and PR state separately.

File returned Scouts in the session TaskList and report IDs separately. Keep them outside the verdict and the closed Scout leg.
