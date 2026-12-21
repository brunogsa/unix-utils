# Review the fixes and draft once

Use one batch review whenever a run includes a fix or reply. Give the reviewer the exact current HEAD, diff from the batch base, SHAs and fresh verdict.

Include full candidate histories, selected marks, Rules and Sites, focused proof, exact local reply draft and developer comments.

Keep the implementing session's internal reasoning private so the reviewer can judge independently. Evaluate the committed code at HEAD and the exact draft bodies.

If the optional [repo-green gate](opt-in-gates.md) ran before drafting, use the HEAD it reported. Refresh focused proof if its edits affect a site or reply claim.

If a correction requires repeating the selected gate to confirm it still passes, run the same suite on the final SHA without another general repair pass.

Unless `--skip-batch-judge` is set, start one new read-only `reviewer` with Opus high (Claude Code) or Astra high (Codex). Use a different reviewer from triage.

Save the review attempt before starting the reviewer so a resumed run cannot start another.

With `--skip-batch-judge`, keep worker proof, evidence for reply claims and checks on the exact draft and current state. Report that the caller opted out of batch review.

## Required result

Ask whether each fix fully satisfies its Rule at every affected Site and whether each exact draft answers its thread accurately.

Include fixes without replies and replies without fixes. Require one row per intended fix or reply, keyed by the stable finding ID.

If one finding gets both a fix and a reply, check both in the same row. The reviewer returns a JSON array in this format.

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

Hold publication for a missing, duplicate, unexpected or malformed row. Never start a second batch review to fill a gap.

## One correction round

Group `not solved` code issues by fix. Send them back once with `mode: correct`, exact IDs, current expected HEAD, provisional evidence and the reviewer's corrections.

If only the reply needs correction, revise the local body once. Update the draft if a code correction changes a link or claim.

Use focused tests or another direct check to prove the correction meets the requirement. For replies, compare the revised body with the source, final code and reviewer's reason.

Recheck any undisputed requirement or claim the correction touched. Record evidence for the final HEAD and exact final draft bodies.

Hold publication if proof is missing or any gap remains. Never run another batch review after corrections.

## Final outcomes and publishable state

Use `mode: finalize` on the same verdict with the proved fix IDs, final applicable SHAs and proof. Save answer-only outcomes and learning records with [record-learning](../../record-learning/SKILL.md).

For each human mark, include the verbatim annotation, original finding and full answer when present. Include the canonical PR URL.
For machine triage, retain AI authorship even when a generated mark triggers a reply on a human thread.

The main session appends each settled finding's record once with its original thread provenance and outcome.
Use the opening comment's database ID for the learning record's `proof_key`. Omit the key if there is no database ID.
Never finalize a finding held for missing proof.

Save the final branch, HEAD, draft fingerprint, source details and snapshot for the push and replies.
