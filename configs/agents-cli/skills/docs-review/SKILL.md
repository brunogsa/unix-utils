---
name: docs-review
description: "Review changed documentation, comments, and logs for accuracy and diagnostic value. Use for /docs-review, review these docs or logs, and quality-gate dispatch."
---

# Documentation and logging review

## 1. Accept or prepare the review inputs

Apply [reviewer standards](../reviewer-standards/SKILL.md) when checking claims against the reviewed revision.

If assigned this review, check the supplied context and report path against the [review leg contract](../../internal-skills/prepare-review-context/SKILL.md). Report missing or unusable inputs as a failure. Otherwise continue at step 2.

For a standalone review, act as coordinator. Use [prepare-review-context](../../internal-skills/prepare-review-context/SKILL.md) for the scope and report path. Follow its coordinator instructions for shared evidence.

Give the prepared inputs and path to one reviewer with a fresh context. Return the reviewer's validated result or failure and stop.

## 2. Review the evidence

Load /code-standards and /doc-standards. Start with the exact diff selected for review. Inspect related source code only to resolve a finding. Base claims about runtime behavior on the supplied evidence.

Compare changed docs, comments, docstrings and log statements with the changed code and its interfaces.
Skip unchanged comment text even when the code on the same line changed.

Load /code-comment-standards for changed comments and docstrings. Check each against the keep-list first. If it fails, recommend deletion and any needed change to a name, type, test or guard. Skip formatting issues for that comment.

For each comment you keep, read the formatting check results for its file. Include only defects and fixes limited to that comment and the spacing around it.

Group those results into one Recommended finding that cites the changed lines. If a replacement would extend beyond the lines you may edit, describe the change in words.

The coordinator uses [shared preparation](../../internal-skills/prepare-review-context/SKILL.md) to get the formatting results. The reviewer bases formatting findings on the supplied results and records what went unchecked if the checker was unavailable.

Load /logging-standards for changed logs. Check that logs and error messages tell readers which operation ran, what they can act on and which cause the code confirmed.

Flag excessive logging, unsuitable levels, missing details that would safely link related events and departures from established structured logging. Use the shared proof for claims about runtime behavior.

Security-review checks for exposure of sensitive data. Correctness-review checks how failures reach callers and looks for unexpected side effects. Agents-md-review checks repository instruction files.

## 3. Write the verdict

Use [write-review-report](../write-review-report/SKILL.md) to write one Markdown report at the supplied path, even with zero findings.
Use `[docs]` as the source tag. Return the verdict path and finding count or report the failure.

The [flowchart](assets/flowchart.md) is for human review. Skip loading it during a run.
