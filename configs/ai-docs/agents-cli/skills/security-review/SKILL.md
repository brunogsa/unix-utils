---
name: security-review
description: "Review changed code for unsafe trust boundaries, missing authorization, and sensitive data exposure. Use for /security-review, defensive security review, and quality-gate dispatch."
---

# Security review

## 1. Accept or prepare the review inputs

For an assigned review leg, validate the prepared context and verdict path against the [review leg contract](../review-common/references/leg-contract.md). Report missing or unusable inputs as a failed leg.

For standalone use, run /review-common to prepare the current scope for this review and obtain a verdict path. Hand the inputs to one fresh reviewer. Use /review-common to validate the resulting verdict, then report its path or the failure.

## 2. Review the evidence

Load /code-standards. Start with the pinned diff and inspect related source only to settle a finding. Use the supplied evidence for runtime claims.

Trace inputs and identity from changed entry points to sensitive operations. Check server-side authorization and resource ownership, especially where an endpoint or service accepts an identifier supplied by another party. Check that input handling preserves isolation at queries, template rendering, file operations, outbound requests, and data decoding.

Check where credentials, tokens, personal data, and raw inputs can be stored, logged, returned, or sent. Report unexplained weakening or suppression of a security control where the control still applies. Ground each finding in a changed path and an observable security consequence. State the affected boundary and recommend a defensive correction.

Use static inspection and the supplied proof. Keep findings at the level needed to fix the control. Do not generate or run exploit payloads, probe targets, or reproduce an intrusion. Mask sensitive values even in scratch artifacts.

Take ownership of disclosure through logs and errors. Send missing diagnostic context that does not disclose sensitive data to docs-and-logging-review.

## 3. Write the verdict

Use the [review leg contract](../review-common/references/leg-contract.md) to write one Markdown verdict at the supplied path, including when no findings survive. Use `[security]` as the source tag. Return the verdict path and finding count or report the failure.

The [flowchart](assets/flowchart.md) is for human review. Skip loading it during a run.
