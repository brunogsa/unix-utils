---
name: write-review-verdict
description: Evaluate candidate findings against pinned review evidence and write a Markdown verdict at the caller's path. Supply the finding grammar or evaluation rubric on request.
user-invocable: false
---

# Write a review verdict

For a format or rubric request, return the relevant reference without writing files.

Use the [standard finding template](references/local-review-template.md) or the [posted-thread, planned-test, or selection variant](references/finding-variants.md).

Other requests may need the [TAC proof finding for another person's PR](references/tac-proof-finding.md) or the [candidate checks](references/validator.md).

For a review, use the scope and evidence fixed for that review, the proposed findings, their routing tags and the exact output path.
Apply the [review principles](references/review-principles.md) and candidate checks.
Use the [review checklists](references/review-checklists.md) or [reliability checklist](references/reliability-checklist.md) for those concerns.

Write accepted findings at the supplied path in the requested format.
Start each code finding's body with the template's **Anchor** line, pinned to the reviewed commit.

Explain why you dropped or merged each proposed finding. If none remain, say explicitly that the review found no issues.

Before returning the result, run [validate-review-verdict](../validate-review-verdict/SKILL.md). Fix reported problems in your prose and JSON examples. Return the path, number of findings and any gaps in the evidence.

The [flowchart](assets/flowchart.md) shows the input and return paths for human review.
