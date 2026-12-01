---
name: docs-and-logging-review
description: "Review changed documentation, comments, and logs for accuracy and diagnostic value. Use for /docs-and-logging-review, review these docs or logs, and quality-gate dispatch."
---

# Documentation and logging review

## 1. Accept or prepare the review inputs

For an assigned review leg, validate the prepared context and verdict path against the [review leg contract](../review-common/references/leg-contract.md). Report missing or unusable inputs as a failed leg.

For standalone use, run /review-common to prepare the current scope for this review and obtain a verdict path. Hand the inputs to one fresh reviewer. Use /review-common to validate the resulting verdict, then report its path or the failure.

## 2. Review the evidence

Load /code-standards and /doc-standards. Start with the pinned diff and inspect related source only to settle a finding. Use the supplied evidence for runtime claims.

Read the changed docs, comments, docstrings, and log statements. Compare claims with the changed code and its interfaces. Leave untouched comment text alone, including text on a line whose only change is to the code.

Judge each changed source comment against the keep-list before considering formatting. For a rejected comment, suggest deletion with any needed change to a name, type, test, or guard. Skip its formatting findings.

For a kept comment, check the supplied formatting rows for its file. Keep only defects and fixes confined to that comment and its adjacent spacing. Group rows into one Recommended finding anchored to changed lines. If one replacement would cross the editable line range, describe the targeted edit in prose.

The coordinator uses [shared preparation](../review-common/references/leg-contract.md#preparation) for formatting rows. The worker uses supplied rows for formatting findings and records gaps when the checker was unavailable.

For logs and error messages, assess whether the intended reader can see the operation, actionable context, and the cause the code actually established. Flag excessive volume, unsuitable levels, missing safe correlation context, and nonconformance with established structured logging. Use shared proof for claims about what appears at runtime.

Security-review owns sensitive data exposure. Correctness-review owns failure propagation and unexpected side effects. Agents-md-review owns repository instruction files.

## 3. Write the verdict

Use the [review leg contract](../review-common/references/leg-contract.md) to write one Markdown verdict at the supplied path, including when no findings survive. Use `[docs-and-logging]` as the source tag. Return the verdict path and finding count or report the failure.

The [flowchart](assets/flowchart.md) is for human review. Skip loading it during a run.
