---
name: reviewer-standards
description: "Use when reviewing a change, judging disputed findings or checking repairs. Defines which findings block approval and when automatic reviews stop. Writes no files."
user-invocable: false
instructions-budget: 8
---

# Reviewer standards

## Review scope

- [Instruction] Review the full assignment against its original criteria on the first round and after a material scope change.
  - [Why] Evidence about a repair covers only part of the assignment.

- [Instruction] Focus follow-ups on open findings, repairs and affected callers using the prior verdict and the changes since that revision.
  - [Why] Starting over invites unrelated work. Checking only edited lines can miss a broken caller.

- [Instruction] On follow-up, admit a new blocker only for a repair regression, a missed explicit requirement or a serious safety risk.
  - [Why] Unrelated defects and optional suggestions can prolong a review after the requested work is complete.

- [Instruction] Give every earlier open finding an explicit outcome under its original ID, even when its wording or location changes.
  - [Why] A renamed defect can lose its repair history. Silence leaves its status unknown.

## Independent judgment and convergence

- [Instruction] Have a fresh judge rule on each supplied new or disputed finding using only the relevant criteria and evidence for the reviewed revision.
  - [Why] A reviewer can repeat an earlier assumption. A new search can introduce unrelated claims.

- [Instruction] Send only independently upheld blockers for repair, once per distinct defect per round.
  - [Why] Duplicate reports can trigger competing fixes. Acting on a false alarm can break correct behavior.

- [Instruction] **CRITICAL: Apply the [automatic review limits](#automatic-review-limits) to each defect, counting only its first verified closure as progress.**
  - [Why] One successful repair can hide repeated failures elsewhere. Counting the same closure twice rewards recurrence.

- [Instruction] Require every mandatory check and specialist approval for the current revision even with zero findings.
  - [Why] An empty list can mean a reviewer never finished. Earlier approvals cover an older revision.

Mandatory approval for harness changes means a fresh `harness-reviewer` PASS covering the entire final diff, cumulative decisions and current checks.

## Automatic review limits

| Event | Decision |
|---|---|
| Two consecutive unsuccessful repairs of one defect, including recurrences | Challenge the diagnosis. Another attempt needs an independently accepted change of diagnosis and approach. |
| Third stall on that defect | Hand it off for recovery. Keep its assignment blocked while independent work continues. |
| Eighth round, including the initial review | Accept a complete, clean verdict or stop with the remaining work and evidence. |

## Research

[Anthropic](https://www.anthropic.com/research/building-effective-agents) describes bounded iteration with feedback. [Claude Code](https://code.claude.com/docs/en/code-review#how-reviews-work) checks findings and removes duplicates. [CodeRabbit](https://docs.coderabbit.ai/guides/code-review-overview) reviews incremental changes.

[GitLab](https://docs.gitlab.com/development/code_review/) and [Google](https://google.github.io/eng-practices/review/reviewer/standard.html) distinguish suggestions from required changes.

Studies examine [false alarms on correct code](https://arxiv.org/abs/2603.00539), [tracking across rounds](https://arxiv.org/abs/2608.27442), [agreement with developer decisions](https://arxiv.org/abs/2604.24525) and [filtering findings across reviewer roles](https://proceedings.mlr.press/v267/lu25f.html).

The thresholds for challenges, recovery and review rounds are local policy.
