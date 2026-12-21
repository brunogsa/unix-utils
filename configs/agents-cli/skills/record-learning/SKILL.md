---
name: record-learning
description: Write what humans decided about review findings to the learning store. Resolve a parsed mark without writing, record a verified verdict outcome, capture and complete pending-draft feedback, or sync completed reviews for learning batches.
user-invocable: false
---

# Record learning

Choose the operation by its inputs. Each prepares or writes records for the learning store that `improve-from-user` and `usage-audit` read.

## Resolve a parsed mark

For `resolve`, give the source type, parsed mark and its origin, original finding, decision or applied commit, and verification evidence. Include the full answer to any question.

Return [the resolved decision](references/resolve-decision.md), reason, decision maker and evidence. If unresolved, return the reason. This operation makes no edits or learning-store writes.

## Record a verdict outcome

For verdicts, accept the final decision, original finding, author, human mark when present, and evidence. Follow the [outcome contract and selection rules](references/outcome-record.md).

Preserve the human's words in `feedback_text`, including the full marker on PRs. For AI-authored marks, omit both `feedback_text` and `developer_note`.

Capture the original finding in `original_finding` and the full answer in `answer` when available.

## Capture and complete pending-draft feedback

For a pending PR draft, use the [draft helper](scripts/draft-outcome.py).

For receipt storage and retries, see the [learning store](scripts/learning_store.py), [retention rules](scripts/retention.py) and [draft tests](scripts/tests/).

- `capture` reads JSON with `pr` (canonical PR URL), `review_id`, `comment_id`, `reviewed_commit`, `original_finding`, and verbatim `feedback_text`. Omit `comment_id` for a mark in the review summary.
  - Number identical marks on the same comment starting at 1. Keep each `occurrence` stable across retries.
  - Prepare the edit or answer first. Include the source's exact `marked_body`, its `expected_body` after removing markers, `requested_operation`, `resolution`, and any full `answer` and `evidence`.
  - Use JSON `null` for the expected body of a deletion.
  - When a reply changes a separate comment, also capture its `target_comment_id`, exact `target_marked_body`, `target_expected_body`, and `target_requested_operation`.
  - Set `source_first` to true when you've verified that deleting the target is safe and requires cleaning up the source first.
  - Save the returned receipt before changing the draft.

- `pending <PR URL>` lists pending records. Before resuming a write, compare the current review and both comment bodies with the saved originals and intended results.

- `complete` reads the receipt's `finding_id`, verified `resolution`, and any `answer` and `evidence`. It writes one human learning and returns the receipt.
  - A repeat returns the original completion. A failure leaves the capture pending.
  - A completed `held` outcome preserves the feedback history.
  - If a marker remains, save a new edit plan to get a separate receipt for that attempt. Submitting the same retry again returns the same receipt.

The receipt store uses the existing learning folder. Use `--learning-folder` for an isolated run.

Learning batches can read the human's captured words while the edit awaits verification. Only completion exposes the resolution and answer.

## Sync completed reviews

With `sync-reviews`, run `python3 ~/unix-utils/configs/agents-cli/lib/review/scripts/capture-review-measures.py`.

The script resumes from saved positions. It updates counts, source references, run data and learning stores using configured repositories, GitHub and local transcripts.

Return its completeness message and exit status to the caller. Exit 1 means incomplete capture. Keep the successful sources and name the missing ones.
