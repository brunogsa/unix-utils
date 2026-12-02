# Review the fixes and draft once

Use a single batch judgment for a run with any fix or reply. Give the
reviewer the pinned current HEAD, batch-base diff and SHAs, fresh verdict,
complete candidate histories, selected marks, Rules and Sites, focused
proof, and exact local reply draft. Include the developer's comments.
Omit the implementing session's internal reasoning so the judgment is
independent. Evaluate committed code at HEAD and the exact draft bodies.

If the optional [repo-green gate](opt-in-gates.md) ran before drafting,
pin its reported HEAD. Refresh focused proof if the gate's edits overlap
an affected site or reply claim. If the gate needs to run after a
correction to establish its opted-in green proof, run the same suite on
the final SHA without a new general repair wave.

Unless `--skip-batch-judge`, dispatch one new read-only `reviewer` using
Opus high (Claude Code) or Astra high (Codex). The earlier triage reviewer
is a separate dispatch. Persist the review attempt before dispatch so
resuming the run cannot send another. In `--skip-batch-judge` mode, retain
worker proof, evidence for reply claims, exact-draft and freshness checks.
Report that the batch judgment was opted out.

## Required result

Ask whether the fixes fully meet their Rules at the affected Sites, and
whether the corresponding draft bodies answer their threads and make
accurate claims. Include selected fixes with no reply, as well as
reply-only findings. Require one row per intended fix or reply disposition,
keyed by the stable finding ID. When one finding gets both a fix and
reply, one row checks both. The reviewer returns a JSON array:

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
A `not solved` row needs a specific correction. Save the expected IDs and
the results to the scratchpad. Run `check-pr-comment-verification.py` with
`--targets <id-array-file> --results <result-array-file>`. A missing,
duplicate, unexpected or malformed row holds publication. Never dispatch
a second batch review to fill a gap.

## One correction round

Group `not solved` code gaps by fix, then hand them back once with
`mode: correct`, exact IDs, current expected HEAD, provisional evidence
and the reviewer's corrections. For a reply-only gap revise the local body
once. Update the draft if a fix's correction changes a link or claim.

Prove the corrected requirement with focused tests or another check that
directly verifies the gap. For replies, compare the updated body to the
source, final code and the reviewer's reason. Recheck any undisputed
requirement or claim that the correction touched. Record evidence against
the final HEAD and exact final draft bodies. Missing proof or a remaining
gap holds publication. No second batch judgment runs after the corrections.

## Final outcomes and publishable state

Use `mode: finalize` on the same verdict with the proved fix IDs, final
applicable SHAs and proof. Save answer-only outcomes and learning records
with [record-finding-outcome](../../record-finding-outcome/SKILL.md).
For each human mark include the verbatim annotation, original finding and full
answer when present. Include the canonical PR URL. For machine triage, retain
AI authorship even when its generated mark triggers a reply on a human thread.
The main session appends each settled finding's record once with its
original thread provenance and outcome. Use the opening comment's database
ID for the learning record's `proof_key`; omit the key when there is no
database ID. Never finalize a finding held for missing proof.
Persist the final branch, HEAD, draft fingerprint, provenance and source
snapshot for the push and replies.
