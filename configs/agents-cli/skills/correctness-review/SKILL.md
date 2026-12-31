---
name: correctness-review
description: "Review a branch for behavior that diverges from intent or breaks a runtime invariant. Use for /correctness-review, logic bugs, reachable edge cases, and quality-gate dispatch."
---

# Correctness review

## 1. Accept or prepare the review inputs

Use [reviewer standards](../reviewer-standards/SKILL.md) when tracing failures through affected callers.

If assigned this review, check the supplied context and report path against the [review leg contract](../../internal-skills/prepare-review-context/SKILL.md). Report missing or unusable inputs as a failure. Otherwise continue at step 2.

For a standalone review, act as coordinator. Use [prepare-review-context](../../internal-skills/prepare-review-context/SKILL.md) for the scope and report path. Follow its coordinator instructions for shared evidence.

Give the prepared inputs and path to one reviewer with a fresh context. Return the reviewer's validated result or failure and stop.

## 2. Review the evidence

Load /code-standards. Start with the diff for the specified revisions. Inspect related code only to settle a finding.

Use the supplied evidence for claims about what happens when the code runs.

For each changed entry point, trace its callers and follow what happens on success and failure. Compare that behavior with the intended behavior.

If you confirm a mismatch, quote the intended behavior and cite the code location in a `[correctness]` finding.

Use the shared `[Intent]` finding when sources are missing, inaccessible, or leave the intended behavior unclear.

Use the `test-standards` checklist for common edge cases and failures. Trace reachable cases specific to the change, including invalid runtime values, encoding and time zones.

Check comparisons, arithmetic, return paths, asynchronous ordering, and side effects visible to callers.

Flag any error the code hides or fallback value it uses that makes a failed operation appear successful.

Flag a correctness check the change disables if the condition it enforces must still hold on the path under review.

To check type constraints, trace how the code creates, changes, and uses values.

Flag optional or mutable fields, overly broad values, and invalid combinations when they break a specific rule that must always hold. Show how construction or a call can produce that invalid state.

Assign a missing behavioral test to testing-review, a purely structural improvement to refactor-check, and a broken trust boundary or disclosure to security-review.

Check how failures reach callers here. If the code reports a failure correctly but the message obscures it, assign the wording to docs-review.

If the same bug occurs in multiple places, report how many and show the first places to fix.

When the input contract allows supporting files, record every location as a `path:line` row under the run directory and use `**Sites file**: <path>` in the verdict.

Base claims about runtime behavior on the shared proof.

## 3. Write the verdict

Use [write-review-report](../write-review-report/SKILL.md) to write one Markdown report at the supplied path, even when there are no findings.
Use `[correctness]` as the source tag. Return the verdict path and finding count or report the failure.

The [flowchart](assets/flowchart.md) is for human review. Skip loading it during a run.
