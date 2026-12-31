# Review the fixes and exact replies

Run mandatory verification even with empty `selected_reviews`. Keep one [shared review](../../dispatch-and-verify-agent/SKILL.md) under [reviewer standards](../../reviewer-standards/SKILL.md) in the run directory or the supplied watch record.

Pin PR, base, trusted sources, selected marks, original IDs, publication rights and checks independently. Measure the current HEAD and exact draft fingerprint together. Validate both on every return. Save a pending round before discovery.

Start a fresh, read-only `reviewer` with Opus high in Claude Code or Astra high in Codex. Choose a different reviewer from the one who handled triage.

Give the reviewer the current HEAD, the diff from the batch base, the commit SHAs and the new verdict.

Include the full redacted thread histories, selected marks, Rules and Sites, focused proof, exact local draft and developer comments.

Keep the implementing session's internal reasoning private. Ask the reviewer to judge the committed code at HEAD and the exact draft replies independently.

For initial fixes and corrections, require focused proof per ID at the expected HEAD. The caller retains full commands. Review exact drafts and affected behavior before any [optional full validation](opt-in-gates.md).

## Required result

Ask whether each fix fully satisfies its Rule at every affected Site and whether each exact draft answers its thread accurately.

Require one row per selected finding ID. Check the decision against the thread and mark even when the developer declines both a fix and a reply.

A ruling cannot authorize a fix or reply the developer declined. Hold any unsupported decision.

Check the fix and reply together in the same row when both apply. Ask the reviewer for a JSON array in this format.

~~~json
[
  {
    "target_id": "1",
    "status": "not solved",
    "evidence": "The retry still intercepts validation failures at src/client.py:88.",
    "correction": "Retry only timeouts and cover validation errors in the focused check."
  }
]
~~~

Require `solved` or `not solved` and checkable evidence for every row.

A `not solved` row needs a specific correction. Save expected IDs and results to the scratchpad. Run `check-pr-comment-verification.py` with `--targets <id-array-file> --results <result-array-file>`.

Hold publication for a missing, duplicate, unexpected or malformed row. Resume missing evidence in the same round. Keep rows as discovery evidence. After releasing discovery, independently confirm each new or disputed candidate once under shared dispatch.

## Recheck repairs and replies

Follow the saved decision. For permitted `repair` actions, group confirmed blockers by fix. Send [address-verdicts](../../address-verdicts/SKILL.md) `mode: correct`, exact authorized IDs, expected HEAD, provisional proof, corrections and the [shared history](../../../formats/review-history.md).

Supply only focused checks per ID. Require provisional SHAs, measured HEAD and focused proof on return. Hold any mismatch.

Revise only authorized local replies. Refresh any affected links and claims. Preserve every prior body, target, thread snapshot, SHA, ruling and proof. Save the new revision and next pending round before reassessment.

Run focused checks first. Have a fresh reviewer recheck earlier IDs, repairs, affected Sites and exact drafts against current histories, including claims a correction touched. Repeat row validation and independent confirmation for new or disputed gaps.

Keep independent verification separate from final approval. After reviewers verify the fixes and drafts, the main session runs [step 7](opt-in-gates.md) once per verified HEAD when row 4 is enabled. Otherwise use focused checks only.

For pending runner repairs refresh focused proof, drafts and affected claims. Repeat independent reassessment before full validation. After later corrections keep general repairs closed. Hold any failure.

Require all mandatory checks and approvals current before recording a final pass.

Hold publication until the shared decision passes with current proof and approvals for the final HEAD and exact bodies. Report outstanding work. On restart, reconcile local commits, remote HEAD and delivery receipts before resuming the saved decision.

## Record verified outcomes before publication

Use `mode: finalize` on the same verdict with the verified fix IDs, their final SHAs and proof. Save answer-only outcomes and learning records with [record-learning](../../../internal-skills/record-learning/SKILL.md).

For each human mark, include the verbatim annotation, original finding and full answer when present. Include the canonical PR URL.

For machine triage, retain AI authorship even when a generated mark triggers a reply on a human thread.

The main session records each settled finding once per [source thread](../../../formats/learning-record.md#pr-thread-identity), including its outcome. Never finalize a finding held for missing proof.

Save the final branch, HEAD, draft fingerprint, source details and snapshot for the push and replies.
