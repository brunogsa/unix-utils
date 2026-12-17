---
name: record-learning
description: Write what humans decided about review findings to the learning store. Resolve a parsed mark without writing, record a verified verdict outcome, capture and complete pending-draft feedback, or sync completed reviews for learning batches.
user-invocable: false
---

# Record learning

Every operation here writes to, or prepares a write to, the learning store that `improve-from-user` and `usage-audit` read. Pick the operation by what the caller holds.

## Resolve a parsed mark

With `resolve`, supply the source kind, parsed mark and provenance, original finding, ruling or applied commit, and verification evidence. Include the full answer for a question. Return [the resolved decision](references/resolve-decision.md), its reason, decision maker, and evidence, or the unresolved reason. This operation makes no edits or learning-store writes.

## Record a verdict outcome

For verdicts, accept the final decision, original finding, author, human mark when present, and evidence. Follow the [outcome contract](references/outcome-record.md) and [selection rules](references/severity-and-selection.md).

Preserve the human words in `feedback_text`, including the full marker on PRs. AI-authored marks omit both `feedback_text` and `developer_note`. Capture the original finding in `original_finding` and the full answer in `answer` when available.

## Capture and complete pending-draft feedback

For a pending PR draft use the local helper `scripts/draft-outcome.py`:

- `capture` reads JSON with `pr` (canonical PR URL), `review_id`, `comment_id`, `reviewed_commit`, `original_finding`, and verbatim `feedback_text`. Omit `comment_id` for a mark in the review summary.
  - Supply a stable 1-based `occurrence` for identical marks on the same comment.
  - Prepare the edit or answer first. Include the exact source `marked_body`, source `expected_body` after marker cleanup, `requested_operation`, `resolution`, and any full `answer` and `evidence`.
  - Use JSON `null` for the expected body of a deletion.
  - When a reply changes a separate comment, also capture its `target_comment_id`, exact `target_marked_body`, `target_expected_body`, and `target_requested_operation`.
  - Set `source_first` to true when a verified safe target deletion requires source cleanup first.
  - Save the returned receipt before changing the draft.

- `pending <PR URL>` returns outstanding captures. Compare the live review and both relevant bodies with their captured preimages and intended results before resuming a write.

- `complete` reads the receipt's `finding_id`, verified `resolution`, and any `answer` and `evidence`. It writes one human learning and returns the receipt.
  - A repeat returns the original completion. A failure leaves the capture pending.
  - A completed `held` outcome preserves the feedback history.
  - Capture a fresh edit plan for a marker that remains live to get a separate attempt receipt. Repeating the same retry capture returns that attempt's receipt.

The receipt store uses the existing learning folder. Use `--learning-folder` for an isolated run. Learning batches can read the human's captured words while the edit awaits verification. Only completion exposes the resolution and answer.

## Sync completed reviews

With `sync-reviews`, run `python3 ~/unix-utils/configs/ai-docs/agents-cli/lib/review/scripts/capture-review-measures.py`. It updates the existing counts, source pointers, run values and learning stores from the configured repositories, GitHub, and local session transcripts, resuming from the stored pointers.

Pass its completeness message and exit status back to the caller. An exit of 1 reports an incomplete capture; keep its successful sources and name the missing ones.
