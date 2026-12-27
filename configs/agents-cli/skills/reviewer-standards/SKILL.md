---
name: reviewer-standards
description: "Use when reviewing a change, judging disputed findings or checking repairs. Defines which findings block approval and when automatic reviews stop. Writes no files."
user-invocable: false
instructions-budget: 8
---

# Reviewer standards

## Review scope

- [Instruction] Review the full assignment in round one and whenever scope or criteria change. Preserve [review history](../../formats/review-history.md) and limits.
  - [Why] Earlier coverage depends on the original assignment.

- [Instruction] On follow-up, review and verify only selected, independently confirmed repairs, affected callers and resulting regressions. Match prior coverage to the full diff and cumulative record. Hold gaps and unexplained edits.
  - [Why] Repeating discovery invites unrelated work. Checking only edited lines can miss a broken caller.

- [Instruction] Within that follow-up scope, admit a new blocker only for a repair regression, a missed explicit requirement or a serious safety risk.
  - [Why] Unrelated defects and optional suggestions can prolong a review after the requested work is complete.

- [Instruction] Account for every previous ID as resolved with evidence or still open. Preserve aliases and reopen only with evidence of recurrence.
  - [Why] A renamed defect can lose its repair history. Silence leaves its status unknown.

## Independent judgment and convergence

- [Instruction] As a discovery reviewer, return only candidate findings and their evidence to the caller.
  - [Why] The caller can release the reviewer before assigning a judge, even when all agent slots are full.

- [Instruction] As the caller, use [shared dispatch](../dispatch-and-verify-agents/SKILL.md) to get a fresh judge's ruling on each new or disputed finding before selecting repairs.
  - [Why] A reviewer can repeat an earlier assumption. Acting on a false alarm can break correct behavior.

- [Instruction] **CRITICAL: As the caller, follow the decision from the installed [review-state.py](../../scripts/review-state.py) for the whole review and each defect.**
  - [Why] The command counts rounds per review and keeps each defect's stall count when a recurrence closes.

- [Instruction] As the caller, require every mandatory check and specialist approval for the current revision even with zero findings.
  - [Why] An empty list can mean a reviewer never finished. Earlier approvals cover an older revision.

Harness changes require a fresh `harness-reviewer` PASS covering the entire assignment, final diff, cumulative decisions and current checks. For follow-ups, combine verified earlier coverage with the focused assessment.

## Research

[Anthropic](https://www.anthropic.com/research/building-effective-agents) describes bounded iteration with feedback. [Claude Code](https://code.claude.com/docs/en/code-review#how-reviews-work) checks findings and removes duplicates. [CodeRabbit](https://docs.coderabbit.ai/guides/code-review-overview) reviews incremental changes.

[GitLab](https://docs.gitlab.com/development/code_review/) and [Google](https://google.github.io/eng-practices/review/reviewer/standard.html) distinguish suggestions from required changes.

Studies examine [false alarms on correct code](https://arxiv.org/abs/2603.00539), [tracking across rounds](https://arxiv.org/abs/2608.27442), [agreement with developer decisions](https://arxiv.org/abs/2604.24525) and [filtering findings across reviewer roles](https://proceedings.mlr.press/v267/lu25f.html).

The thresholds for challenges, recovery and review rounds are local policy.
