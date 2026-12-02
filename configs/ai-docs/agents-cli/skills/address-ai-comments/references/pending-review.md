# Address marks in a pending review

1. Locate the PR's verified snapshot and staged receipts. Call
   [edit-pending-pr-review](../../edit-pending-pr-review/SKILL.md) to read
   the authenticated reviewer's draft. Match each finding by PR, reviewed
   commit, review and comment ID. Preserve the original body, human edits,
   anchors, stamp and footer. For a summary finding, omit the comment ID
   and match the saved finding boundaries unambiguously.
2. Recover incomplete records with
   [record-finding-outcome](../../record-finding-outcome/SKILL.md) for the PR.
   Reconcile their saved requests against current GitHub state before
   inspecting new marks. On matching readback complete the recorded outcome;
   on a changed target report its ID and preserve the human's edit.
3. Call [parse-ai-markers](../../parse-ai-markers/SKILL.md) with each original
   and current body. Report malformed marks and ambiguous source attribution.
   Prepare one record per human mark, including exact text, original finding,
   reviewed SHA, PR/review/comment identity and occurrence among identical
   marks.
4. Use the read-only `resolve` operation of [record-finding-outcome](../../record-finding-outcome/SKILL.md) for each pending-review mark. Answer questions against the pinned code before applying instructions.
   Fold supported answers into submit-ready PT-BR prose. When evidence
   undermines the finding, report the evidence and hold it for the human.
   A note keeps the finding. Apply an instruction to the comment itself.
   Only an explicit request to remove a finding authorizes its deletion.
5. Compose one change per comment starting from the current human-edited
   text. Strip only processed marks. Retain unrelated prose, unresolved marks
   and evidence. Hold conflicting requests. Persist each intended operation,
   starting body as `marked_body`, exact desired body as `expected_body`,
   answer and evidence in the proposed capture. Call record-finding-outcome
   to capture every mark before the first remote write. If any capture fails,
   stop before changing the comment. Capture held feedback as well. Complete
   its record with the reason and evidence after verifying the draft still
   contains the held finding.
6. Send the prepared operation to edit-pending-pr-review and complete each
   associated outcome only after verified readback. If the review was submitted
   or changed, leave the capture available for learning and reconciliation.
   Use the new verified body as the baseline on the next round. Preserve
   the earlier original in the learning record.
7. Return the draft URL and counts of verified, held, and malformed marks.
   The human submits the review. Run no new code review for this operation.
