---
name: review-fix-diff
description: Collect optional review choices when addressing comments or verdicts. Review the fix diff only as requested. Write verdicts and return consolidated findings.
user-invocable: false
---

# Review the fix diff

## Review choices

The outermost address workflow collects these choices once during preflight. Show this notice alongside the questions.

> A fresh reviewer checks every finding, including replies and decisions to leave the code unchanged. Each correction gets a focused recheck before closure.
>
> Optional reviewers check the whole batch for other issues. They report findings without making changes.

Ask each question separately with **No** as the default and **Yes** to opt in. If the client shows only questions, include the notice in the question text on each screen.

| Choice | Question |
|---|---|
| `correctness` | Should I run `$correctness-review` to check whether the fixes introduce bugs or break existing behavior? |
| `testing` | Should I run `$testing-review` to find missing test cases or tests that would pass even if the fix failed? |
| `refactor` | Should I run `$refactor-check` to find ways to simplify the changed code without changing its behavior? |

Save `selected_reviews` in the caller's run state. Include only the keys the user chose, for example `["testing", "refactor"]`. With `--auto`, show the notice and use the defaults without prompting.

Reuse saved choices on resume or handoff so the user never answers twice. An empty list skips all optional reviews. The caller still verifies repairs under [shared dispatch](../../skills/dispatch-and-verify-agent/SKILL.md) and [reviewer standards](../../skills/reviewer-standards/SKILL.md).

## Run the selected reviews

Use the caller's repository, comparison range, rules for local changes and any supplied review context, spec or plan.

Run the [selected reviews](references/code-reviewer-tail-pair.md) together in one report-only round on the final fix diff. Skip the rest. Return report paths, findings and any failed or skipped checks.

Reviewers never apply fixes. For new findings, offer a separate [address-verdicts](../../skills/address-verdicts/SKILL.md) run on findings the user selects. Never prompt in `--auto`.

The [flowchart](assets/flowchart.md) is for human readers. Do not load it during execution.
