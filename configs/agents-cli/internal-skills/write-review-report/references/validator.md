# Shared finding validation

Use the agreed code snapshot, prepared diff and recorded evidence. In quality-gate, apply this rubric during [independent confirmation](../../../skills/quality-gate/SKILL.md) of each candidate. Remove duplicates when combining results from different reviews.

## Confirm the claim and anchor

- Verify that the cited code exists, the triggering input can reach it, and surrounding guards do not already prevent the defect. Reuse source already open for a nearby finding.
- When the recorded expected and observed results match, drop the claim. State what the evidence establishes and what remains unproven.
- If the anchor points to the wrong code, correct it. Cite the smallest range that explains the defect. The [PR adapter](../../../skills/pr-review/SKILL.md) separately handles where GitHub allows comments.

- Drop a finding whose author confidence is below 80%. Record the location and reason. For a false positive, name the evidence that disproves it.

- During independent confirmation, return a decision and confidence for every candidate.

## Merge duplicates

Merge candidates that share an underlying defect and fix. Write one finding per defect even when several share a line.

Keep the highest severity the evidence supports. Follow the ownership rules for each review and break ties using the confidence from independent confirmation.
Preserve supporting evidence and source tags that explain the overlap. Report what you merged and dropped.
