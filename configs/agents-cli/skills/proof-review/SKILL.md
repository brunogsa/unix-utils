---
name: proof-review
description: "Review verification evidence for a branch or PR before publishing. Use on /proof-review, 'check the proof', or quality-gate's proof leg. Prepare shared check receipts once, then judge them against proof-standards."
---

# Proof review

Find missing, failed, or invalid proof for the reviewed change. Follow [proof-standards](../proof-standards/SKILL.md) when judging what a result proves.

A preparation-only request writes and returns the shared inventory and check receipts. A judgment request consumes that inventory without running those checks again.

## 1. Prepare proof once

Run [proof preparation](references/prepare-proof.md) in the coordinating session before dispatching reviews. When called by quality-gate, use its pinned review scope, risk tier, check requirements, and run directory.

For a standalone run, use [prepare-review-context](../prepare-review-context/SKILL.md) to pin the review context and [rate-change-risk](../rate-change-risk/SKILL.md) to classify the change. Read local proof from that context. For a PR review, take the pinned CI evidence supplied by the caller and use the GitHub path in proof preparation. Include the available plan scoped to the review in either mode.

## 2. Review the prepared inputs

Dispatch a fresh-context reviewer with the prepared inventory, risk tier, and its unique findings and evidence paths. Give each repeated reviewer the same prepared inventory. When dispatched as the reviewer, read the inventory and apply [the proof rubric](references/review-proof.md) yourself.

## 3. Hand findings to the caller

Check that each findings file is present and records a result. Keep proof findings report-only. Return the findings and evidence sections to the coordinator. The coordinator writes local evidence sections in one update while preserving other content. For a PR review, include proof findings in the verdict and leave local evidence files untouched. Standalone, report the findings and evidence paths.

## Flowchart

[Human-facing workflow](assets/flowchart.md). Read the numbered steps above when executing the skill.
