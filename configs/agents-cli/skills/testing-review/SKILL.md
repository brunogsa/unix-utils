---
name: testing-review
description: "Review changed tests and behavioral coverage for /testing-review or quality-gate. Write a verdict on gaps and weak assertions, or prepare assertion evidence only for a coordinator."
---

# Testing review

## 1. Accept or prepare the review inputs

Apply [reviewer standards](../reviewer-standards/SKILL.md) to test gaps and evidence of repaired coverage.

For an evidence-only request, use the supplied pinned diff and run directory. Prepare assertion evidence below, return its path, failure or reason to skip, then stop.

If assigned this review, check the supplied context and report path against the [review leg contract](../../internal-skills/prepare-review-context/SKILL.md). Report missing or unusable inputs as a failure. Otherwise continue at step 2.

For a standalone review, act as coordinator. Use [prepare-review-context](../../internal-skills/prepare-review-context/SKILL.md) for the scope and report path. Follow its coordinator instructions for shared evidence, including the assertion check below.

Give the prepared inputs and path to one reviewer with a fresh context. Return the reviewer's validated result or failure and stop.

### Prepare assertion evidence

If the diff includes changed test files present in the reviewed snapshot, follow the [assertion lens](references/assertion-lens.md) preparation once. Share the evidence path or failure across runs and retries. Otherwise report that no test files remain to scan.

## 2. Review the evidence

Load /code-standards and /test-standards. Start with the diff for the specified revisions. Inspect related code only to settle a finding.

Use the supplied evidence for claims about what happens when the code runs.

After GREEN, apply the [assertion review](../test-standards/SKILL.md) to the final diff, including edits since RED. Trace each changed behavior to the tests that would fail if it regressed.

Use the `test-standards` checklist to find gaps, then look for cases specific to this change. Cite a concrete counterexample for each assertion defect.

Check that a reader can verify each case and that assertions cover exactly what the title promises. Beyond two enclosing groups (JavaScript `describe`, Python classes or Go `t.Run`), flag nesting only when it obscures the behavior. Exclude the test itself.

Flag assertions that recompute the expected result from production logic, unnecessary order assumptions, and mocks of internal implementation details.

Check for unjustified skips, focus markers that suppress other tests, removed tests without equivalent coverage, and snapshots accepted without evidence that the changed behavior is intended.

For each finding, name the behavior the tests no longer protect. Prefer test titles that describe behavior. Avoid naming internal calls or using references readers need another document to understand.

For changed test files present in the reviewed snapshot, follow the [assertion lens](references/assertion-lens.md) review steps. Judge each flag against the source yourself. Leave the shared evidence untouched and never dispatch another worker.

Use coverage only when supplied. If the report shows a changed branch or condition that no test covers, name an input that reaches it and propose a concrete test.

A coverage percentage or an uncovered statement outside a decision is insufficient evidence on its own.

Rate missing behavior coverage `Recommended`. If the only gap is a missing test named in the plan and compare-plan-and-tests is active, leave it to that skill.

This review covers weak assertions in existing tests and missing scenarios the plan did not name.

## 3. Write the verdict

Use [write-review-report](../write-review-report/SKILL.md) to write one Markdown report at the supplied path, even when there are no findings.

Use `[testing]` as the source tag. Return the verdict path and finding count or report the failure.

The [flowchart](assets/flowchart.md) is for human review. Skip loading it during a run.
