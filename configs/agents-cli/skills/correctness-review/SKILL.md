---
name: correctness-review
description: "Review a branch for behavior that diverges from intent or breaks a runtime invariant. Use for /correctness-review, logic bugs, reachable edge cases, and quality-gate dispatch."
---

# Correctness review

## 1. Accept or prepare the review inputs

For an assigned review leg, validate the prepared context and verdict path against the [review leg contract](../prepare-review-context/SKILL.md). Report missing or unusable inputs as a failed leg.

For standalone use, run /prepare-review-context to get the current scope and verdict path. Give the inputs to one fresh reviewer.
Use /validate-review-verdict to check the verdict, then report its path or the failure.

## 2. Review the evidence

Load /code-standards. Start with the pinned diff and inspect related source only to settle a finding. Use the supplied evidence for runtime claims.

Trace the changed entry points through their callers, success paths, and failure paths.
Compare their behavior with the established intent. For a confirmed divergence, quote
the specific intent and cite the code location in a `[correctness]` finding.
Use the shared `[Intent]` finding for absent, unavailable, or unresolved intent sources.

Check reachable empty or boundary inputs, invalid runtime values, timeouts and retries, encoding and time zones, repeated or concurrent calls, and partial failure.
Check comparisons, arithmetic, return paths, asynchronous ordering, and side effects visible to callers.
Flag swallowed errors or fallback values that make a failed operation appear successful.
Flag a newly suppressed correctness check if it still protects an invariant on the reviewed path.

Trace how the code constructs, changes, and uses values to test type constraints.
Flag optional or mutable fields, overly broad values, and invalid combinations when they violate a concrete invariant. Name the construction or call path that makes the invalid state reachable.

Assign a missing behavioral test to testing-review, a purely structural improvement to refactor-check, and a broken trust boundary or disclosure to security-review.
Review failure propagation here. If the code reports a failure correctly but the message obscures it, assign the wording to docs-review.

For a shared bug pattern, report the count and first actionable sites.
When the input contract permits supporting artifacts, record the full list as `path:line` rows under the run directory and use `**Sites file**: <path>` in the verdict.
Use shared proof for runtime claims.

## 3. Write the verdict

Use [write-review-verdict](../write-review-verdict/SKILL.md) to write one Markdown verdict at the supplied path, even when there are no findings.
Use `[correctness]` as the source tag. Return the verdict path and finding count or report the failure.

The [flowchart](assets/flowchart.md) is for human review. Skip loading it during a run.
