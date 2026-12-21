---
name: testing-review
description: "Review changed tests and behavioral coverage for gaps and weakened assertions. Use for /testing-review, review these tests, and quality-gate dispatch."
---

# Testing review

## 1. Accept or prepare the review inputs

If a coordinator assigned you this review, check the supplied context and report path against the [review leg contract](../prepare-review-context/SKILL.md). Report this review as failed if any input is missing or unusable.

For a standalone review, run /prepare-review-context for the current scope and report path. Give both to one reviewer with a fresh context.

Run /validate-review-report on the result. Return the report path or explain why validation failed.

## 2. Review the evidence

Load /code-standards and /test-standards. Start with the diff for the specified revisions. Inspect related code only to settle a finding.

Use the supplied evidence for claims about what happens when the code runs.

Trace each changed behavior to the tests that would fail if it regressed. Use the `test-standards` checklist to find gaps, then look for cases specific to this change. Check observable results and the effect of behavior-preserving refactors.

Check that a reader can verify each case and that assertions cover exactly what the title promises. Beyond two enclosing groups (JavaScript `describe`, Python classes or Go `t.Run`), flag nesting only when it obscures the behavior. Exclude the test itself.

Flag assertions that recompute the expected result from production logic, unnecessary order assumptions, and mocks of internal implementation details.

Check for unjustified skips, focus markers that suppress other tests, removed tests without equivalent coverage, and snapshots accepted without evidence that the changed behavior is intended.

For each finding, name the behavior the tests no longer protect. Prefer test titles that describe behavior. Avoid naming internal calls or using references readers need another document to understand.

When the diff changes test files, run the [assertion lens](references/assertion-lens.md) on them. It finds tests whose bodies assert nothing that the code under test controls.

Use coverage only when supplied. If the report shows a changed branch or condition that no test covers, name an input that reaches it and propose a concrete test.

A coverage percentage or an uncovered statement outside a decision is insufficient evidence on its own.

Rate missing behavior coverage `Recommended`. If the only gap is a missing test named in the plan and compare-plan-and-tests is active, leave it to that skill.

This review covers weak assertions in existing tests and missing scenarios the plan did not name.

## 3. Write the verdict

Use [write-review-report](../write-review-report/SKILL.md) to write one Markdown report at the supplied path, even when there are no findings.

Use `[testing]` as the source tag. Return the verdict path and finding count or report the failure.

The [flowchart](assets/flowchart.md) is for human review. Skip loading it during a run.
