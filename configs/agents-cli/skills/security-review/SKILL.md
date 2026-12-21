---
name: security-review
description: "Review changed code for unsafe trust boundaries, missing authorization, and sensitive data exposure. Use for /security-review, defensive security review, and quality-gate dispatch."
---

# Security review

## 1. Accept or prepare the review inputs

If a coordinator assigned you this review, check the supplied context and verdict path against the [review leg contract](../prepare-review-context/SKILL.md). Report this review as failed if any input is missing or unusable.

For a standalone review, run /prepare-review-context to get the current scope and verdict path. Give the inputs to one reviewer with a fresh context.
Run /validate-review-verdict on the returned verdict, then report its path or the failure.

## 2. Review the evidence

Load /code-standards. Start with the diff for the specified revisions. Inspect related code only to resolve a finding.

Use the supplied evidence for claims about what happens when the code runs.

Follow each input and the caller’s identity from the changed entry points to any sensitive operations.

Check that the server verifies permissions and resource ownership, especially where an endpoint or service accepts an identifier supplied by another party.

Check that inputs cannot cross isolation boundaries during queries, template rendering, file operations, outbound requests, or data decoding.

Check where the code can store, log, return, or send credentials, tokens, personal data, and raw inputs.

Report any change that weakens or suppresses an applicable security control without explanation.

For each finding, identify the changed code path and the trust boundary it affects. Explain the observable security risk and recommend a fix.

Review the code by reading it and the supplied proof. Include only the details needed to fix the security control.

Do not generate or run exploit payloads, probe targets, or reproduce an intrusion. Mask sensitive values even in temporary files.

Report sensitive data exposure through logs and errors here. Refer missing diagnostic context to docs-review when there is no sensitive data exposure.

## 3. Write the verdict

Use [write-review-verdict](../write-review-verdict/SKILL.md) to write one Markdown verdict at the supplied path, even when there are no findings.
Use `[security]` as the source tag. Return the verdict path and finding count or report the failure.

The [flowchart](assets/flowchart.md) is for human review. Skip loading it during a run.
