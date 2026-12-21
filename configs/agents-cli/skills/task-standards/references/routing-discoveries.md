# Routing discoveries

## Harness repairs

- [Instruction] File a `[Harness]` task if a check could catch similar defects or repeated rule violations without a manually maintained list.
  - [Why] A check can prevent repeat fixes. A manually maintained list goes stale.
  - [Example] If a request describes a skill's job but the skill fails to trigger, file a `[Harness]` task to fix its description.

- [Instruction] Investigate and fix a missing, crashing or inaccurate tool in Bruno's global setup as a `[Harness]` task without asking, unless he explicitly deferred it.
  - [Why] Bruno has already approved these repairs, so there is no need to wait for approval each session.

- [Instruction] For `[Harness]` fixes that change only prose, give `direct-coder` the file and the command that checks it. Use Opus where supported and the pinned role on Codex.
  - [Why] Prose has no executable failing test. The document checker can still catch format errors.

- [Instruction] Use the [TDD chain](../../test-driven-development/SKILL.md) for every `[Harness]` code change. Use Opus for all three roles where supported and the pinned roles on Codex.
  - [Why] Independent verification confirms that the intended defect caused the test failure.

- [Instruction] Close each `[Harness]` task in the session that identified it. Never defer it to a later batch.
  - [Why] Later sessions can encounter the same failure until someone fixes it.

## Blockers and other discoveries

Fix a missing or incorrect document, test or script during the current task if it blocks progress. For Drift during implementation, follow [implement](../../implement/SKILL.md).

A discovery is an existing problem, gap in test coverage, or error in text you notice during other work. Classify it using the rules below, then record it with [tasklist](../../tasklist/SKILL.md).

- [Instruction] **Scout rule**. Automatically add a pre-existing issue to the task list as `[Scout]` when no other discovery rule applies.
  - [Why] Asking about each Scout encourages skipping issues or mixing unrelated fixes into the current commit.
  - [Example] Budget overruns, problems the linter misses, unused configuration, type-check failures, circular dependencies and dead code.

- [Instruction] **Give every Scout its own tasklist entry** with your recommendation to fix or skip it. Never filter findings or group them under a label like "investigate the failures".
  - [Why] Only the user or a qualified judge they asked to review it in a fresh context can decide when to act.

- [Instruction] Write each Scout entry with what is wrong, where it is (`path:line`), and the impact if it is left alone.
  - [Why] A bare label made me ask what a Scout meant and what it risked before I could triage it.
  - [Example] Bad: "Scout 1: SOQL limit". Good: "`getSchools` SOQL caps at 10 schools, so an 11th school's sync silently drops. Prior: fix, 1 line."

- [Instruction] If an approved Scout describes a defect already on the default branch, start from that branch and fix it in a separate small PR.
  - [Why] A fix in a feature PR must wait for that feature to ship.

- [Instruction] If the current change introduced an approved Scout, fix it in the same PR.
  - [Why] The team can review, ship and revert the fix with the change that caused it.

- [Instruction] Drop a Scout if a later PR in the same stack already fixes the defect.
  - [Why] The fix ships with the stack, so a separate fix is duplicate work.

- [Instruction] If a flaky or missing test falls within the current goal, file it as `[Harness]`. Never label it `[Scout]`.
  - [Why] We fix gaps in the current goal as we work. They need no separate triage.

- [Instruction] If a missing test falls outside the current goal, file it as `[Side]`. Never label it `[Scout]`.
  - [Why] A test the goal does not need is separate work, and a Scout would imply a defect in code the goal never touches.

- [Instruction] File a wrong doc, code comment, or PR text as `[Harness]` with the `[Recommended]` mark, never as a `[Scout]`.
  - [Why] I skip review for these small fixes, but incorrect text can mislead agents and their tools.

- [Instruction] Correct errors in a doc, code comment, or PR text as you find them. Make each correction in the PR responsible for that text, never in a separate PR.
  - [Why] The fix is too small to review on its own, and the owning PR already carries the context.

- [Instruction] Never raise a Scout from a commit-message fix.
  - [Why] A commit-message fix changes no code, so a Scout raised during it is about code the task never touched.
