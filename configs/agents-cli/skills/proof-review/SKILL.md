---
name: proof-review
description: "Review verification evidence for a branch or PR before publishing. Use on /proof-review, 'check the proof', or quality-gate's proof leg. Prepare shared check receipts once, then judge them against proof-standards."
---

# Proof review

Find missing, failed, or invalid proof for the reviewed change. Follow [proof-standards](../proof-standards/SKILL.md) before running local checks with production variables and when judging what a result proves.

If asked only to prepare the review, write and return the shared inventory and check receipts. If asked to judge proof, use that inventory without rerunning the checks.

## 1. Prepare proof once

Run [proof preparation](references/prepare-proof.md) in the coordinating session before dispatching reviews. When called by quality-gate, use its pinned review scope, risk tier, check requirements, and run directory.

For a standalone run, pin the local evidence with [prepare-review-context](../prepare-review-context/SKILL.md) and classify the change with [rate-change-risk](../rate-change-risk/SKILL.md).

For a PR review, follow the GitHub proof preparation steps with the caller's pinned CI evidence.

In either mode, include the parts of any available plan that apply to the review.

## 2. Review the prepared inputs

Start a reviewer with fresh context. Give it the prepared inventory, risk tier and unique paths for its findings and evidence.

For repeated reviews, give every reviewer the same inventory.

When dispatched as the reviewer, read the inventory and apply [the proof rubric](references/review-proof.md) yourself.

## 3. Hand findings to the caller

Verify that each findings file exists and records a result. Return findings and evidence to the coordinator without applying fixes.

- For local reviews, the coordinator updates all evidence sections together and preserves unrelated content.
- For PRs, include findings in the verdict and leave local evidence files untouched.
- For standalone runs, report the findings and evidence paths.

## Flowchart

[Human-facing workflow](assets/flowchart.md). Read the numbered steps above when executing the skill.
