---
name: reviewer-standards
description: "Use when reviewing a change, judging disputed findings or checking repairs. Defines which findings block approval and when automatic reviews stop. Writes no files."
user-invocable: false
instructions-budget: 8
---

# Reviewer standards

## Review scope

- [Instruction] Review the full assignment in round one and whenever scope or criteria change. Preserve [review history](../../formats/review-history.md) and follow the installed [review-state.py](../../scripts/review-state.py) decision.
  - [Why] Earlier coverage depends on the original assignment.

- [Instruction] For unchanged scope and criteria, check only selected repairs of every severity and their effects. Use the delta, full diff and cumulative record as context.
  - [Why] Repeating discovery invites unrelated work. Checking only edited lines can miss a broken caller.

- [Instruction] On focused follow-up, report only new Important findings for repair regressions, missed explicit requirements or serious safety risks.
  - [Why] A new suggestion can prolong a review after the requested work is complete.

- [Instruction] Account for every previous ID as resolved with evidence or still open. Preserve aliases and reopen only with evidence of recurrence.
  - [Why] A renamed defect can lose its repair history. Silence leaves its status unknown.

## Independent judgment and convergence

- [Instruction] **CRITICAL: Choose the cheapest adequate isolated [repair check](../proof-review/SKILL.md) per ID. Expensive checks require the evidence gap and why cheaper checks cannot close it.**
  - [Why] A broad run can repeat work without testing the repaired behavior.

- [Instruction] Explain what fails and why with a reproducer, expected and observed behavior, impact and evidence. Label any proposed fix as an example.
  - [Why] The same defect can have several valid repairs.

- [Instruction] As the caller, follow [shared dispatch](../dispatch-and-verify-agent/SKILL.md) for review decisions and fresh independent rulings only on new, materially disputed or changed claims.
  - [Why] A reviewer can repeat an earlier assumption. Acting on a false alarm can break correct behavior.

- [Instruction] As the caller, require every current check and specialist approval even with zero findings. Accept earlier passes only for [validated skips](../../formats/review-history.md#dispatch) with verified unchanged inputs.
  - [Why] An empty list can mean a reviewer never finished. Changed inputs require fresh judgment.

For personal harness changes, use [shared dispatch](../dispatch-and-verify-agent/SKILL.md) to verify coverage through integration.

## Research

[Anthropic](https://www.anthropic.com/research/building-effective-agents) describes bounded iteration with feedback. [Claude Code](https://code.claude.com/docs/en/code-review#how-reviews-work) checks findings and removes duplicates. [CodeRabbit](https://docs.coderabbit.ai/guides/code-review-overview) reviews incremental changes.

[GitLab](https://docs.gitlab.com/development/code_review/) and [Google](https://google.github.io/eng-practices/review/reviewer/standard.html) distinguish suggestions from required changes.

Studies examine [false alarms on correct code](https://arxiv.org/abs/2603.00539), [tracking across rounds](https://arxiv.org/abs/2608.27442), [agreement with developer decisions](https://arxiv.org/abs/2604.24525) and [filtering findings across reviewer roles](https://proceedings.mlr.press/v267/lu25f.html).

The thresholds for challenges, recovery and review rounds are local policy.
