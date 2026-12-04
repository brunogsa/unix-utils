---
name: prepare-review-context
description: "Pin a repository comparison and write reusable review inputs to the caller’s context directory. Use for standalone or coordinated review."
user-invocable: false
---

# Prepare review context

## Reuse a prepared context

When given a prepared context directory, read its receipts and compare the repository, comparison range and working-tree policy with the requested scope. Return the existing directory, any caller-supplied verdict path and any missing or mismatched inputs. Stop here so each reviewer sees the same snapshot even if HEAD moves. The caller handles any required preparation.

## 1. Prepare the review context

Resolve the repository, merge base, comparison start, and reviewed commit in the caller. The comparison starts at the merge base on a full review and at the prior reviewed commit on an incremental review. Reuse the caller's pinned intent and risk inputs.

For a standalone review without a pinned scope, run `resolve-base-ref.py` and require a valid HEAD and merge base.

A base-only request returns the validated base, common ancestor and reviewed commit.

Default the verdict path to `verdict_<skill>_<branch>_<timestamp>.md` in CWD. Accept a caller-supplied path. Pass the exact path to `/address-verdicts`.

Run `scripts/prepare-review-context.py --repo <root> --base-sha <merge-base> --start-sha <comparison-start> --reviewed-sha <head> --out-dir <run-dir>/context`. Use `--working-tree` only when a local standalone skill or comment tail explicitly reviews tracked worktree changes. Keep that diff distinct from commit receipts.

Use `--exclude-through <base-tip-sha>` on incremental review to exclude imported base history. Use `--diff-file <patch>` on full PR review after matching the adapter snapshot's identity to the pinned review.

Follow [the leg contract](references/leg-contract.md) to finish preparation and record the inputs. When dispatching several reviewers, publish preparation once before starting any reviewer. Standalone review skills use the same contract for their one leg.

## 2. Supply context to reviewers

Pass the same context to each leg with its skill name and its own exact verdict path. Each reviewer owns its rubric and output. Prepare once again only when the scope or inputs change. A retry uses the same context and a fresh output path.

Return the context directory and missing inputs to each caller. The caller owns its verdict and can request [verdict writing](../write-review-verdict/SKILL.md) separately.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it: the steps above win; regenerate it when the flow changes.
