---
name: review-fix-diff
description: Review changes made to address comments for correctness, test quality and refactoring. Writes verdicts and returns consolidated findings.
user-invocable: false
---

# Review the fix diff

Use the repository and comparison range the caller supplied. Follow their rules for local changes. Use any review context, spec or plan they provided.

Review changed code once for correctness, refactoring and test quality using [the follow-up workflow](references/code-reviewer-tail-pair.md).

Return report paths, findings and any failed or skipped checks. Apply fixes only after the user selects them.
