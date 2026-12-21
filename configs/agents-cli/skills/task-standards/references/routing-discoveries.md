# Routing discoveries

## Harness repairs

- [Instruction] For prose-only `[Harness]` fixes, give `direct-coder` the file and its checker command. Use Opus where supported and the pinned role on Codex.
  - [Why] Prose has no executable failing test. The document checker can still catch format errors.

- [Instruction] Use the [TDD chain](../../test-driven-development/SKILL.md) for every `[Harness]` code change. Use Opus for all three roles where supported and the pinned roles on Codex.
  - [Why] Independent verification confirms that the intended defect caused the test failure.

- [Instruction] Close each `[Harness]` task in the session that identified it. Never defer it to a later batch.
  - [Why] Feature work keeps taking priority over deferred fixes, so each future session pays the same cost.

- [Instruction] File a `[Harness]` when a check without a hand-maintained list could detect the class of defect you fixed by hand or a repeated rule violation.
  - [Why] A check can prevent repeat fixes, but a hand-maintained list quickly goes stale.
  - [Example] If I describe a workflow by the skill's job and the skill doesn't trigger, file a `[Harness]` to fix its description. Loading it once misses the next request.

- [Instruction] Investigate and fix a missing, crashing or inaccurate tool in Bruno's global setup as a `[Harness]` task without asking, unless he explicitly deferred it.
  - [Why] Standing authorization avoids waiting on the same repair in every session.

## Blockers and other discoveries

When a missing or incorrect document, test or script costs time and blocks the task, repair it during the task. Apply the category rules below. During implementation, use [implement](../../implement/SKILL.md) for Drift.

A discovery is a pre-existing issue, test gap, or wrong text noticed during other work. Classify it with the rules below, then record it with [tasklist](../../tasklist/SKILL.md).

- [Instruction] **Scout rule**. Automatically add a pre-existing issue to the task list as `[Scout]` when no other discovery rule below applies.
  - [Why] Asking about each Scout encourages skipping issues or mixing unrelated fixes into the current commit.
  - [Example] Budget overruns, lint gaps, dead config, type-check failures, circular dependencies and dead code.

- [Instruction] **Give every Scout its own tasklist entry** with your fix-or-skip prior. Never filter findings or group them under a label like "investigate the failures".
  - [Why] Only the human or a qualified fresh-context judge they requested can decide when to address each Scout.

- [Instruction] Write each Scout entry with what is wrong, where it is (`path:line`), and the impact if it is left alone.
  - [Why] A bare label made me ask what a Scout meant and what it risked before I could triage it.
  - [Example] Bad: "Scout 1: SOQL limit". Good: "`getSchools` SOQL caps at 10 schools, so an 11th school's sync silently drops. Prior: fix, 1 line."

- [Instruction] Fix an approved Scout whose defect already exists on the default branch in its own small PR, cut from that branch.
  - [Why] A fix in a feature PR must wait for that feature to ship. I repeated this rule in 4 sessions.

- [Instruction] If the current change introduced an approved Scout, fix it in the same PR.
  - [Why] The team can review, ship and revert the fix with the change that caused it.

- [Instruction] Drop a Scout whose defect a later PR in the same stack already fixes.
  - [Why] The fix ships with the stack, so a separate fix is duplicate work.

- [Instruction] File a flaky or missing test inside the current goal as `[Harness]`, not `[Scout]`.
  - [Why] We fix gaps in the current goal as we work. They need no separate triage.

- [Instruction] File a missing test outside the current goal as `[Side]`, not `[Scout]`.
  - [Why] A test the goal does not need is separate work, and a Scout would imply a defect in code the goal never touches.

- [Instruction] File a wrong doc, code comment, or PR text as `[Harness]` with the `[Recommended]` mark, never as a `[Scout]`.
  - [Why] I skip review for these small fixes, but incorrect text can mislead agents and their tools.

- [Instruction] Fix a wrong doc, code comment, or PR text as we go in the PR that owns the text, never in its own PR.
  - [Why] The fix is too small to review on its own, and the owning PR already carries the context.

- [Instruction] Never raise a Scout from a commit-message fix.
  - [Why] A commit-message fix changes no code, so a Scout raised during it is about code the task never touched.
