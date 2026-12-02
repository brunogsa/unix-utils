---
name: prepare-review-verdict
description: Prepare or validate a review verdict against its pinned context. Preparation writes the verdict. Confirmation appends dropped findings. Validation returns diagnostics.
user-invocable: false
---

# Prepare review verdict

Accept the review scope, candidate findings, evidence and output path. For a validation request accept the existing verdict and return check results without editing it.

Apply [review principles](references/review-principles.md) and the [validation rubric](references/validator.md) against the supplied context. Use the [checklists](references/review-checklists.md) or [reliability checklist](references/reliability-checklist.md) when reviewing those concerns. Record the reason for each rejected or merged candidate.

Render accepted findings in the [verdict format](references/local-review-template.md), including a complete no-findings verdict where applicable. Preserve caller-supplied routing tags.

Validate finding bodies with `~/unix-utils/configs/ai-docs/agents-cli/scripts/review-verdict/check-finding-bodies.py <verdict>` and return its exit status and violations.

For routed GitHub finding bodies, accept the caller’s JSON array as a file and run the same checker with `--findings-json <file>`. Return the exit status and individual violations.

For confirmation, run the same directory’s `get-confirmed-findings.py <legs.json> --verdict <merged verdict>`. It returns kept and dropped findings as JSON and appends the dropped section to the verdict.

Return the verdict path, counts and any failed checks.
