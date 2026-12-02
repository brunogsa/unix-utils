# Address marks in a pending review

## Find and validate the sources

1. Locate the PR's verified snapshot and staged receipts. Call
   [edit-pending-pr-review](../../edit-pending-pr-review/SKILL.md) to read
   the authenticated reviewer's pending draft. Match the PR, reviewed commit
   and review ID. Use the staged body for each exact finding ID or
   unambiguous summary boundary. Keep the review's commit as the provenance
   when the PR branch moves.

2. Recover outstanding captures through
   [record-finding-outcome](../../record-finding-outcome/SKILL.md).
   Compare the saved source and target requests with the current draft.
   Complete a record when both intended results are verified. Resume
   the first unverified operation in the saved order if its preimage
   still matches. Preserve changed human text and prepare a fresh
   decision from the live draft.

3. Scan the review summary, inline findings and draft replies. For a
   staged finding, pass the original and current bodies to
   [parse-ai-markers](../../parse-ai-markers/SKILL.md). For a reply in the
   authenticated reviewer's pending draft, verify its author, review ID,
   comment ID and thread parent. Parse its human-authored text using an
   empty original when it has no staged body. Read the parent and thread
   for context. If the parent has no verified staged finding, use the
   verified thread context for a standalone question or instruction.
   For a marker-only comment with no staged original, verify ownership
   and draft membership before treating its request as standalone.
   Hold requests that depend on a finding you cannot identify.

## Resolve and verify on GitHub

4. Use the read-only `resolve` operation of [record-finding-outcome](../../record-finding-outcome/SKILL.md). Answer questions against the pinned evidence. Put supported answers and dispositions in the draft in submit-ready PT-BR.

   For each `AI?`, keep the question wording with its marker removed and add a standalone answer under visible **Pergunta** and **Resposta** labels in the source body. Edit a source reply in place in its original thread, even when the answer also warrants revising its parent finding. Put an embedded question's Q&A in the finding or summary that contained it.

   Preserve a finding when addressing a note. If evidence undermines a finding, preserve it and put the evidence in the draft for the reviewer.

   An instruction may revise a finding. Require an explicit request to delete a finding. A marker-only comment asking to remove itself can be deleted by its verified ID even without a staged finding.

5. Compose one change per current body. Preserve anchors, stamps, footers, unrelated prose and unresolved marks.

   Where an instruction from a reply revises another draft body, verify that edit before cleaning the source reply.

   For an explicit parent deletion, process the source reply first to guard against a cascade. Hold a deletion that could remove unrelated replies or a question's Q&A. Keep other dispositions in the reply when the parent is outside the pending review or the mark has no staged finding.

6. Before the first remote write, capture each mark's exact text, comment
   ID (omit for summary), matching original finding or verified thread
   context, reviewed commit, PR, review ID and occurrence among identical
   marks. Save the exact source and target preimages, intended bodies,
   operation order, answer and evidence through record-finding-outcome.
   Stop a write if any required capture fails. Capture held feedback
   and verify the mark remains before completing it as held. If that
   mark remains on a later run, reassess it and capture a changed plan
   before editing.

7. Send the prepared operations through edit-pending-pr-review. Complete each outcome after readback verifies the response and the removal of only the processed mark.

   For a question in a reply, read back the original reply by comment ID, verify its thread parent, and compare its exact body with the captured intended Q&A body. Require that verification even if the parent revision is already verified. For an embedded question, verify the exact intended Q&A body at its original finding ID or summary boundary.

   Delete a marker-only reply that contains no questions after verifying its disposition in the same draft or when its only mark explicitly requests its own deletion. Re-create a deleted question reply only when authorized to correct a prior deletion error.

   On a concurrent edit, re-read and reconcile before attempting another write. Re-read the whole pending draft to verify all responses and list remaining marks by comment ID or summary. Return the draft URL and counts of verified, held and malformed marks. The human submits the review.
