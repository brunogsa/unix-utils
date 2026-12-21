---
name: testing-review
description: "Review changed tests and behavioral coverage for gaps and weakened assertions. Use for /testing-review, review these tests, and quality-gate dispatch."
---

# Testing review

## 1. Accept or prepare the review inputs

For an assigned review leg, validate the prepared context and verdict path against the [review leg contract](../prepare-review-context/SKILL.md). Report missing or unusable inputs as a failed leg.

For standalone use, run /prepare-review-context for the current scope and obtain a verdict path. Give the inputs to one fresh reviewer.

Run /validate-review-verdict on the result, then report the path or the failure.

## 2. Review the evidence

Load /code-standards and /test-standards. Start with the pinned diff and inspect related source only to settle a finding. Use the supplied evidence for runtime claims.

Trace each changed behavior to the tests that would fail if it regressed. Check observable results, boundary and failure cases, and the effect of behavior-preserving refactors.

Flag assertions that recompute the expected result from production logic, unnecessary order assumptions, and mocks of internal implementation details.

Check for unjustified skips, focus markers that suppress other tests, removed tests without equivalent coverage, and snapshots accepted without evidence that the changed behavior is intended.

For each finding, name the behavior that lost protection. Prefer test titles that describe behavior. Avoid implementation calls and references readers need another document to decode.

When the diff changes test files, run the [assertion lens](references/assertion-lens.md) on them. It finds tests whose bodies assert nothing that the code under test controls.

Use coverage only when supplied. For a changed branch or condition the report shows as uncovered, name the input that reaches it and propose a concrete test. A coverage percentage or an uncovered straight-line statement alone is insufficient evidence.

Rate missing behavior coverage `Recommended`. When compare-plan-and-tests is active, leave the absence of a named planned test to that skill if that is the only gap.

This review covers weak assertions in existing tests and missing scenarios the plan did not name.

## 3. Write the verdict

Use [write-review-verdict](../write-review-verdict/SKILL.md) to write one Markdown verdict at the supplied path, including when no findings survive. Use `[testing]` as the source tag. Return the verdict path and finding count or report the failure.

The [flowchart](assets/flowchart.md) is for human review. Skip loading it during a run.
