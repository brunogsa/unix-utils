# Routing discoveries

## Harness repairs

- File a `[Harness]` task if a check could catch similar defects or repeated rule violations without a manually maintained list.
  - A check can prevent repeat fixes. A manually maintained list goes stale.
  - Example. If a request describes a skill's job but the skill fails to trigger, file a `[Harness]` task to fix its description.

- Investigate and fix a missing, crashing or inaccurate tool in Bruno's global setup as a `[Harness]` task without asking, unless he explicitly deferred it.
  - Bruno has already approved these repairs, so there is no need to wait for approval each session.

- For `[Harness]` fixes that change only prose, give `direct-coder` the file and the command that checks it. Use Opus where supported and the pinned role on Codex.
  - Prose has no executable failing test. The document checker can still catch format errors.

- Use the [TDD chain](../../test-driven-development/SKILL.md) for every `[Harness]` code change. Use Opus for all three roles where supported and the pinned roles on Codex.
  - Independent verification confirms that the intended defect caused the test failure.

- Close each `[Harness]` task in the session that identified it. Never defer it to a later batch.
  - Later sessions can encounter the same failure until someone fixes it.

## Blockers and other discoveries

Fix missing or incorrect documents, tests or scripts blocking the current task within its repair permissions. For Drift during implementation, follow [implement](../../implement/SKILL.md).

For an inherited blocker, try equivalent focused verification first. Record which obligation it proves. If verification still depends on a repair, isolate the smallest authorized prerequisite on a separate branch from its owning base. Rerun the original check after repair. Keep unverified evidence blocked and continue independent work.

A discovery is an existing problem, gap in test coverage, or error in text you notice during other work. Classify it using the rules below, then record it with [tasklist](../../tasklist/SKILL.md).

- **Scout rule**. Automatically add a pre-existing issue to the task list as `[Scout]` when no other discovery rule applies.
  - Asking about each Scout encourages skipping issues or mixing unrelated fixes into the current commit.
  - Example. Budget overruns, problems the linter misses, unused configuration, type-check failures, circular dependencies and dead code.

- **Give every Scout its own tasklist entry** with your recommendation to fix or skip it. Never filter findings or group them under a label like "investigate the failures".
  - Only the user or a qualified judge they asked to review it in a fresh context can decide when to act.

- Write each Scout entry with what is wrong, where it is (`path:line`), and the impact if it is left alone.
  - A bare label made me ask what a Scout meant and what it risked before I could triage it.
  - Example. Bad: "Scout 1: SOQL limit". Good: "`getSchools` SOQL caps at 10 schools, so an 11th school's sync silently drops. Prior: fix, 1 line."

- During automatic review, compare the pinned base and reviewed revision under the same conditions. Use the immediate parent for stacked PRs. Record both revisions, the check or input and each result.
  - A new failure or measurable worsening belongs to the current change. Limit the finding and repair to the regression.
  - Keep unchanged unrelated defects as pending Scouts even with a review run ID. Hold uncertain origin pending until the comparison resolves it.

- Fix approved regressions in the PR that caused them. For approved inherited repairs, branch separately from the owning base, including the stack parent when it owns the defect.
  - Only authorized local auto-solve can dispatch a separate automatic repair after selection. Preserve task permissions, required verification and review. Leave publication to the caller's explicit authority.

- Keep inherited tasks live until an approved repair passes verification or an authorized offload succeeds. Verify any claimed fix in a later PR before closing a duplicate.
  - A pending proposal or a later PR alone cannot establish that the defect is fixed.

- If a flaky or missing test falls within the current goal, file it as `[Harness]`. Never label it `[Scout]`.
  - We fix gaps in the current goal as we work. They need no separate triage.

- If a missing test falls outside the current goal, file it as `[Side]`. Never label it `[Scout]`.
  - A test the goal does not need is separate work, and a Scout would imply a defect in code the goal never touches.

- File a wrong doc, code comment, or PR text as `[Harness]` with the `[Recommended]` mark, never as a `[Scout]`.
  - I skip review for these small fixes, but incorrect text can mislead agents and their tools.

- Correct errors in a doc, code comment, or PR text as you find them. Make each correction in the PR responsible for that text, never in a separate PR.
  - The fix is too small to review on its own, and the owning PR already carries the context.

- Never raise a Scout from a commit-message fix.
  - A commit-message fix changes no code, so a Scout raised during it is about code the task never touched.
