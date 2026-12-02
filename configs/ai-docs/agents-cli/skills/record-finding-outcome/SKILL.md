---
name: record-finding-outcome
description: Resolve a parsed review mark into an outcome without writing, capture human feedback before a draft edit, or record a verified decision and return its durable receipt.
user-invocable: false
---

# Record finding outcome

With `resolve`, supply the source kind, parsed mark and provenance, original finding, ruling or applied commit, and verification evidence. Include the full answer for a question. Return [the resolved decision](references/resolve-decision.md), its reason, decision maker, and evidence, or the unresolved reason. This operation makes no edits or learning-store writes.

For verdicts, accept the final decision, original finding, author, human mark
when present, and evidence. Follow the [outcome contract](references/outcome-record.md)
and [selection rules](references/severity-and-selection.md).
Preserve the human words in `feedback_text` (including the full marker on PRs);
AI-authored marks omit both
`feedback_text` and `developer_note`. Capture the original finding in
`original_finding` and the full answer in `answer` when available.

For a pending PR draft use the local helper `scripts/draft-outcome.py`:

- `capture` reads JSON with `pr` (canonical PR URL), `review_id`, `comment_id`,
  `reviewed_commit`, `original_finding`, and verbatim `feedback_text`. Omit
  `comment_id` for a mark in the review summary.
  Supply a stable 1-based `occurrence` for identical marks on the same comment.
  Prepare the edit or answer first. Include `marked_body` (the preimage),
  `expected_body` (the desired result), `requested_operation`, `resolution`,
  and any full `answer` and `evidence` so a retry can verify the result.
  Save the returned receipt before changing the draft.
- `pending <PR URL>` returns outstanding captures. Compare the live review and
  comment to the captured preimage and intended result before resuming a write.
- `complete` reads the receipt's `finding_id`, verified `resolution`, and any
  `answer` and `evidence`. It writes one human learning and returns the receipt.
  A repeat returns the original completion. A failure leaves the capture pending.

The receipt store uses the existing learning folder. Use `--learning-folder`
for an isolated run. Learning batches can read the human's captured words while
the edit awaits verification. Only completion exposes the resolution and answer.
