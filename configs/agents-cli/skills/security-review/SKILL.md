---
name: security-review
description: "Review changed code for unsafe trust boundaries, missing authorization, and sensitive data exposure. Use for /security-review, defensive security review, and quality-gate dispatch."
---

# Security review

## 1. Accept or prepare the review inputs

Use [reviewer standards](../reviewer-standards/SKILL.md) when assessing risk and checking mitigations.

If assigned this review, check the supplied context and report path against the [review leg contract](../../internal-skills/prepare-review-context/SKILL.md). Report missing or unusable inputs as a failure. Otherwise continue at step 2.

For a standalone review, act as coordinator. Use [prepare-review-context](../../internal-skills/prepare-review-context/SKILL.md) for the scope and report path. Follow its coordinator instructions for shared evidence.

Give the prepared inputs and path to one reviewer with a fresh context. Return the reviewer's validated result or failure and stop.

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

Use [write-review-report](../write-review-report/SKILL.md) to write one Markdown report at the supplied path, even when there are no findings.
Use `[security]` as the source tag. Return the verdict path and finding count or report the failure.

The [flowchart](assets/flowchart.md) is for human review. Skip loading it during a run.
