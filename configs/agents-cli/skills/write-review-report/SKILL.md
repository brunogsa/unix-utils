---
name: write-review-report
description: Evaluate candidate findings against pinned review evidence and write a Markdown review report at the caller's path. Supply the finding grammar or evaluation rubric on request.
user-invocable: false
---

# Write a review report

For a format or rubric request, return only the requested material. Skip evaluation and file writes.

Use the [review report](../../formats/review-report.md) and [finding format](../../formats/finding/FORMAT.md). Check [variants](../../formats/finding/finding-variants.md) for posted threads, planned tests and selections.

For proof findings on another person’s PR, use the [TAC proof format](../../formats/finding/tac-proof-finding.md). Locate `#### UTAC-<n>` in the spec or plan and `#### DTAC-<n>` in the plan.

Copy the actual score, evidence and requirement from [proof-review](../proof-review/SKILL.md). Cite the [proof scale](../proof-standards/SKILL.md) for each score.

For a review, use the scope and evidence fixed for that review, the proposed findings, their routing tags and the exact output path.

Apply the [review principles](references/review-principles.md) to rank severity and the [candidate checks](references/validator.md) to evaluate findings.

Use the [review checklists](references/review-checklists.md) or [reliability checklist](references/reliability-checklist.md) for those concerns.

Write accepted findings at the supplied path in the requested format.

Start each code finding's body with the template's **Anchor** line. Use `Reviewed commit` in `<RUN_DIR>/stamp.md` or the `HEAD` you read during review.

Explain why you dropped or merged each proposed finding. If none remain, say explicitly that the review found no issues.

Before returning the result, run [validate-review-report](../validate-review-report/SKILL.md). Fix reported problems in your prose and JSON examples. Return the path, number of findings and any gaps in the evidence.

The [flowchart](assets/flowchart.md) shows the input and return paths for human review.
