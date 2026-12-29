# Verify findings and fixes

## Fix authorization

For `quality-gate-run-dir: <RUN_DIR>`, resume the [review history](../../../formats/review-history.md) in `<RUN_DIR>/review.json`. Preserve the original reviewed SHA, independent expected assignment path, ID map, ruling evidence paths, edit policy, decision and repair proof.

Before §4 on a gate handoff, match each selected heading to its authorized original ID. Require `fail`, `can_review`, independent confirmation and action `repair` for that ID. Hold contradictions. Return the updated history, evidence paths, actions, open IDs, checks and commits to the gate.

For standalone runs, preserve the caller's exact selection and marks. Keep review state beside the verdict per checkout. Pin the original selection, criteria, required reviewer and checks before editing. Use `automatic` only for authorized corrections. In `single`, report and stop after assessment. Preserve report-only and colleague restrictions.

The [PR handoff](pr-comments-handoff.md) leaves verification with the caller. Require its authorized repair decision on correction and current pass on finalization.

Use the same [shared dispatch](../../dispatch-and-verify-agent/SKILL.md) before edits and on every return. Validate against the independently pinned assignment and measured revision. Include working changes and proposed remote text when applicable.

## Review each selected finding

Follow [reviewer standards](../../reviewer-standards/SKILL.md) throughout. Save the pending round before dispatch. Preserve the original scope and caller permissions on resume.

After the initial batches, include answers, skips and invalid decisions even without edits. For each ID supply the verdict path and heading, original request, mark, evidence, branch, HEAD, committed diff and proof.

Have a fresh read-only `reviewer` check each result against the request. Require one evidenced `sufficient` or `insufficient` assessment per ID. Ask for the smallest correction for each gap.

Release discovery before independent confirmation of new or disputed defects. Reuse matching rulings once. Selection alone cannot prove a fix. Hold missing, malformed, conflicting or stale results.

## Verify corrections before closure

Save each SHA, approach and proof or gap under `Fix verification pending` before handing off. Retain the original ID through renames, challenges and recovery.

When `fail` and `can_review` permit, batch only authorized confirmed blockers marked `repair` through §4 with the prior evidence. Record attempted original IDs and append the pending round with the measured revision.

Record suggestions the authorized patch also resolved as verification evidence only. Keep their original IDs outside the edit batch.

[Choose a repair check](../../proof-review/SKILL.md) before each repair rerun. Run or verify it before review dispatch. For every executable repair check, including corrections, return the updated reviewed plan with current evidence per original ID.

For gate repairs, return current evidence per original ID, including covered suggestions, for fresh approval by the original specialist role.

Give a fresh reviewer the [repair scope](../../reviewer-standards/SKILL.md), prior verdict, cumulative record, actual changes, affected callers and current proof.

Require explicit resolution of each earlier blocker and current approvals and checks. Hold unsupported gaps, blocked repairs and outstanding recovery. Report each pending ID, marks, SHAs and next action. Leave learning and outcomes open.

Finalize once under §5 only after `pass` for the relevant assignment. Cite the final fix SHA in `APPLIED` and its **Fix anchor**. Preserve earlier commits and proof. Send every scout to TaskList immediately and include its ID in the report.

## Resume pending fixes

Inspect commits and current changes before editing. Reconcile interrupted writes against the saved evidence. Resume missing evidence in the same round. Reuse valid results and verify any existing correction before deciding whether another repair is permitted.

## Report the result

Report `Fix verification: passed` for sufficient results, `corrected` for verified corrections or `failed` for unresolved work. For the gate, return `fix verification: not applicable` without commits and list unresolved decisions separately. Elsewhere use `not applicable` only when nothing required judgment.

Return proof and SHAs. Stack mode and quality-gate hold publication on failure.
