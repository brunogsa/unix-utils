---
name: docs-review
description: "Review changed documentation, comments, and logs for accuracy and diagnostic value. Use for /docs-review, review these docs or logs, and quality-gate dispatch."
---

# Documentation and logging review

## 1. Accept or prepare the review inputs

For an assigned review leg, validate the prepared context and verdict path against the [review leg contract](../prepare-review-context/SKILL.md). Report missing or unusable inputs as a failed leg.

For a standalone review, run /prepare-review-context to get the current scope and verdict path. Send the inputs to one fresh reviewer.
Run /validate-review-verdict on the result, then report the verdict path or the failure.

## 2. Review the evidence

Load /code-standards and /doc-standards. Start with the pinned diff and inspect related source only to settle a finding. Use the supplied evidence for runtime claims.

Compare changed docs, comments, docstrings and log statements with the changed code and its interfaces.
Skip unchanged comment text even when the code on the same line changed.

Judge each changed source comment against the keep-list before considering formatting. For a rejected comment, suggest deletion with any needed change to a name, type, test, or guard. Skip its formatting findings.

For a kept comment, check its file's formatting rows. Include only defects and fixes confined to that comment and its adjacent spacing.
Group rows into one Recommended finding anchored to changed lines. If a replacement would cross the editable line range, describe the edit in prose.

The coordinator uses [shared preparation](../prepare-review-context/SKILL.md) for formatting rows. The worker uses supplied rows for formatting findings and records gaps when the checker was unavailable.

Check that logs and error messages tell the intended reader what operation ran, what they can act on and what cause the code established.
Flag excessive volume, unsuitable levels, missing safe correlation context and deviations from established structured logging. Use shared proof for runtime claims.

Security-review owns sensitive data exposure. Correctness-review owns failure propagation and unexpected side effects. Agents-md-review owns repository instruction files.

## 3. Write the verdict

Use [write-review-verdict](../write-review-verdict/SKILL.md) to write one Markdown verdict at the supplied path, even with zero findings.
Use `[docs]` as the source tag. Return the verdict path and finding count or report the failure.

The [flowchart](assets/flowchart.md) is for human review. Skip loading it during a run.
