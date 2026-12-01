# Shared finding validation

Use the pinned snapshot, prepared diff and available receipts. In quality-gate, the [independent confirmation](../../quality-gate/references/confirmation-pass.md) uses this rubric for each candidate. The merge owns cross-leg deduplication.

## Confirm the claim and anchor

- Verify that the cited code exists, the triggering input can reach it, and surrounding guards do not already prevent the defect. Reuse source already open for a nearby finding.
- If a receipt supplies expected and observed results, drop the claim when they match. Keep any evidence gap visible. Record what existing evidence establishes and what it leaves unproven.
- Correct an anchor that mislocates the defect. Use the smallest range that explains it. The [PR adapter](../../pr-review/references/findings-routing.md) handles GitHub's commentable lines separately.
- Drop a finding whose author confidence is below 80%. Record the location and reason. For a false positive, name the evidence that disproves it.

- During independent confirmation, return a decision and confidence for every candidate.

## Merge duplicates

Merge candidates sharing an underlying defect and fix. Preserve distinct defects at the same line. Keep the highest supported severity, use the leg contract to assign the owner, and use confirmation confidence to break ties. Keep supporting evidence and source tags that explain the overlap. Report what merged and what was dropped.
