---
name: route-session-discoveries
description: "Classify an observed issue, test gap, or documentation defect. Routes it to the appropriate session task category and returns its task ID."
user-invocable: false
---

# Route session discoveries

Accept the discovery, location, impact, and relationship to the current goal. Apply the rules below to choose its category, severity, and destination. For a session task, pass the classified entry to [track-session-tasks](../track-session-tasks/SKILL.md) and return the task ID.

## Scout discipline

- [Instruction] **Scout rule** -- auto-add a pre-existing issue to the task list as `[Scout]` when no other discovery route below applies.
  - [Why] Per-Scout confirmation friction tempts skipping; auto-add neutralizes the temptation and keeps commits clean.
  - [Example] Budget overruns, lint gaps, dead config, type-check failures, circular deps, dead code.

- [Instruction] **Surface every Scout in its own tasklist entry** -- never pre-filter; give each your fix-or-skip prior, and never bundle findings under an umbrella like "investigate the failures".
  - [Why] Only the human, or a qualified fresh judge they requested, triages a scout as now-vs-later - each as its own entry.

- [Instruction] Write each Scout entry with what is wrong, where it is (`path:line`), and the impact if it is left alone.
  - [Why] A bare label made me ask what a Scout meant and what it risked before I could triage it.
  - [Example] Bad: "Scout 1: SOQL limit". Good: "`getSchools` SOQL caps at 10 schools, so an 11th school's sync silently drops. Prior: fix, 1 line."

- [Instruction] Fix an approved Scout whose defect already exists on the default branch in its own small PR, cut from that branch.
  - [Why] Inside a feature PR, the fix waits on that feature's release; I restated this routing in 4 sessions.

- [Instruction] Fix an approved Scout that the current change introduced inside the PR that owns that change.
  - [Why] The fix then reviews, ships and reverts together with the code that caused it.

- [Instruction] Drop a Scout whose defect a later PR in the same stack already fixes.
  - [Why] The fix ships with the stack, so a separate fix is duplicate work.

- [Instruction] File a flaky or missing test inside the current goal as `[Harness]`, not `[Scout]`.
  - [Why] A test gap in the goal's own code is harness work fixed as we go, not a defect for me to triage.

- [Instruction] File a missing test outside the current goal as `[Side]`, not `[Scout]`.
  - [Why] A test the goal does not need is separate work, and a Scout would imply a defect in code the goal never touches.

- [Instruction] File a wrong doc, code comment, or PR text as `[Harness]` with the `[Recommended]` mark, never as a `[Scout]`.
  - [Why] The fix is small and I do not review it, but wrong text misleads the AI and the harness.

- [Instruction] Fix a wrong doc, code comment, or PR text as we go in the PR that owns the text, never in its own PR.
  - [Why] The fix is too small to review on its own, and the owning PR already carries the context.

- [Instruction] Never raise a Scout from a commit-message fix.
  - [Why] A commit-message fix changes no code, so a Scout raised during it is about code the task never touched.

- [Instruction] Give every `[Scout]`, `[Harness]` and `[Side]` task subject a second mark right after its category.
  - [Why] I triage by impact, `[Important]` first, and the mark lets me do that without opening each entry.

  - [Example] `[Important]` when code behavior is wrong or unguarded.

  - [Example] `[Recommended]` when a doc, code comment or PR text is outdated or wrong, or a test is missing or flaky.

  - [Example] `[Nit]` when behavior is unchanged and nothing is outdated: structure, naming, duplication, readability, or wording that could read better.
