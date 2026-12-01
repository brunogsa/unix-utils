---
name: review-common
description: "Prepare one immutable context and validate review findings for quality-gate, individual review skills, and comment-review tails. Internal workflow for review callers."
user-invocable: false
---

# Shared review workflow

## 1. Prepare the review context

Resolve the repository, merge base, comparison start, and reviewed commit in the caller. The comparison starts at the merge base on a full review and at the prior reviewed commit on an incremental review. Reuse the caller's pinned intent and risk inputs.

For a standalone caller without a pinned scope, use the [git and base resolution rules](../quality-gate/references/resolve-spec-plan-base.md#base-ref). Give its output the name `verdict_<skill>_<branch>_<timestamp>.md` in CWD and accept it as an explicit path in `/address-verdicts`. A caller can choose its own exact path.

Run `scripts/prepare-review-context.py --repo <root> --base-sha <merge-base> --start-sha <comparison-start> --reviewed-sha <head> --out-dir <run-dir>/context`. Use `--working-tree` only when a local standalone skill or comment tail explicitly reviews tracked worktree changes. Keep that diff distinct from commit receipts.

Use `--exclude-through <base-tip-sha>` on incremental review to exclude imported base history. Use `--diff-file <patch>` on full PR review after matching the adapter snapshot's identity to the pinned review.

Follow [the leg contract](references/leg-contract.md) to finish preparation and record the inputs. When dispatching several reviewers, publish preparation once before starting any reviewer. Standalone review skills use the same contract for their one leg.

## 2. Supply context to reviewers

Pass the same context to each leg with its skill name and its own exact verdict path. Each reviewer owns its rubric and output. Prepare once again only when the scope or inputs change. A retry uses the same context and a fresh output path.

The [optional comment-review tails](references/code-reviewer-tail-pair.md) use this directly for their limited review scope.

## 3. Validate findings once

Read every produced artifact. Use the [validator](references/validator.md) across findings to confirm the triggering code and anchor, remove duplicates, and retain supporting evidence. Use the [local verdict template](references/local-review-template.md) and `scripts/check-finding-bodies.py <verdict>` on the final surface. Quality-gate performs these steps during confirmation and merge. The GitHub adapter owns comment anchoring and publication.

[Flowchart](assets/flowchart.md) shows the preparation, dispatch handoff, and validation boundaries.
