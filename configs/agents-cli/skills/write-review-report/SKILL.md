---
name: write-review-report
description: Evaluate candidate findings against pinned review evidence and write a Markdown review report at the caller's path. Supply the finding grammar or evaluation rubric on request.
user-invocable: false
---

# Write a review report

For a format or rubric request, return only the requested material. Skip evaluation and file writes.

Apply [reviewer standards](../reviewer-standards/SKILL.md) to discovery. Keep the report’s candidate checks separate from the caller’s independent ruling.

Use the [review report](../../formats/review-report.md) and [finding format](../../formats/finding/FORMAT.md). Check [variants](../../formats/finding/finding-variants.md) for posted threads, planned tests and selections.

For proof findings on another person’s PR, use the [TAC proof format](../../formats/finding/tac-proof-finding.md). Follow the [TAC format](../../formats/tac.md) to find user criteria in the spec or plan and delivery criteria in the plan.

Copy the status, actual score, evidence and requirement from [proof-review](../proof-review/SKILL.md). Cite the [proof scale](../proof-standards/SKILL.md) for each score. Report the missing observation for each proof gap.

For a review, use the scope and evidence fixed for that review, the proposed findings, their routing tags and the exact output path.

Rank severity with the [review principles](references/review-principles.md). Apply the [candidate checks](references/validator.md) once per proposed finding for this report.

Preserve mandatory check, intent and review diagnostics. Return inherited evidence to the coordinator for [task routing](../task-standards/SKILL.md). Severity alone grants no repair or publication permission.

Use the [review checklists](references/review-checklists.md) or [reliability checklist](references/reliability-checklist.md) for those concerns.

Write accepted findings at the supplied path in the requested format.

Start each code finding's body with the template's **Anchor** line. Use `Reviewed commit` in `<RUN_DIR>/stamp.md` or the `HEAD` you read during review.

Explain why you dropped or merged each proposed finding. If none remain, say explicitly that the review found no issues.

Run [validate-review-report](../validate-review-report/SKILL.md) once on the written report. Correct flagged prose and JSON examples and recheck the revision. If the input is unusable or validation still fails, return the diagnostics and failure status.

On success, return the validated path, finding count and evidence gaps. Callers reuse this result. Quality-gate still confirms findings independently and validates its merged report.

The [flowchart](assets/flowchart.md) is for human review. Skip loading it during a run.
