---
name: review-fix-diff
description: Collect optional review choices when addressing comments or verdicts. Review the fix diff only as requested. Write verdicts and return consolidated findings.
user-invocable: false
---

# Review the fix diff

## Review choices

The outermost address workflow collects these choices once during preflight. Show this notice alongside the questions so users know what still runs if they decline every review.

> A fresh LLM judge always checks the findings and fixes, even if you skip every optional review. Optional reviewers only report findings.

Ask each question separately with **No** as the default and **Yes** to opt in. If the client shows only questions, include the notice in the question text on each screen.

| Choice | Question |
|---|---|
| `correctness` | Should a reviewer check whether the fixes introduce bugs or break existing behavior? |
| `testing` | Should a reviewer check for missing test cases or tests that would pass even if the fix failed? |
| `refactor` | Should a reviewer look for ways to simplify the changed code without changing its behavior? |

Save `selected_reviews` in the caller's run state. Include only the keys the user chose, for example `["testing", "refactor"]`. With `--auto`, show the notice and use the defaults without prompting.

Reuse saved choices on resume or handoff so the user never answers twice. An empty list skips all optional reviews. The caller still runs its judge.

## Run the selected reviews

Use the caller's repository, comparison range, rules for local changes and any supplied review context, spec or plan.

Run each [selected review](references/code-reviewer-tail-pair.md) once on the fix diff. Skip the rest. Return report paths, findings and any failed or skipped checks.

Reviewers never apply fixes. For new findings, offer a separate [address-verdicts](../address-verdicts/SKILL.md) run on findings the user selects. Never prompt in `--auto`.

The [flowchart](assets/flowchart.md) is for human readers. Do not load it during execution.
