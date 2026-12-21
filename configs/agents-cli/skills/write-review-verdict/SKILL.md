---
name: write-review-verdict
description: Evaluate candidate findings against pinned review evidence and write a Markdown verdict at the caller's path. Supply the finding grammar or evaluation rubric on request.
user-invocable: false
---

# Write a review verdict

For a format or rubric request, return the relevant reference without writing files.
Choose the [standard finding template](references/local-review-template.md), [posted-thread, planned-test, or selection variant](references/finding-variants.md),
[TAC proof finding for another person's PR](references/tac-proof-finding.md), or [candidate checks](references/validator.md).

For a review, accept the pinned scope and evidence, candidate findings, routing tags and exact output path.
Apply the [review principles](references/review-principles.md) and candidate checks.
Use the [review checklists](references/review-checklists.md) or [reliability checklist](references/reliability-checklist.md) for those concerns.

Write accepted findings at the supplied path in the requested format.
Start each code finding's body with the template's **Anchor** line, pinned to the reviewed commit.
Record why you dropped or absorbed each candidate. Write an explicit no-findings verdict if none remain.

Run [validate-review-verdict](../validate-review-verdict/SKILL.md) on the result before handoff. Resolve diagnostics in authored prose and JSON examples. Return the path, finding count and evidence gaps.

The [flowchart](assets/flowchart.md) shows the input and return paths for human review.
