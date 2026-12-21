---
name: prepare-review-context
description: "Pin a repository comparison and write reusable review inputs to the caller’s context directory. Use for standalone or coordinated review."
user-invocable: false
---

# Prepare review context

## Reuse a prepared context

If the caller supplies a prepared context directory, read its receipts. Compare the repository, comparison range and working-tree policy with the requested scope.

Return the existing directory, any caller-supplied verdict path and any missing or mismatched inputs. Stop here so every reviewer sees the same snapshot even if HEAD moves.
The caller handles any required preparation.

## 1. Prepare the review context

Have the caller resolve the repository, merge base, comparison start and reviewed commit.
A full review starts at the merge base. An incremental review starts at the previous reviewed commit. Reuse the caller's pinned intent and risk inputs.

For a standalone review without a pinned scope, run `resolve-base-ref.py` and require a valid HEAD and merge base.

A base-only request returns the validated base, common ancestor and reviewed commit.

Default the verdict path to `verdict_<skill>_<branch>_<timestamp>.md` in CWD. Accept a caller-supplied path. Pass the exact path to `/address-verdicts`.

Run `scripts/prepare-review-context.py --repo <root> --base-sha <merge-base> --start-sha <comparison-start> --reviewed-sha <head> --out-dir <run-dir>/context`.
Use `--working-tree` only when a local standalone skill or comment tail explicitly reviews tracked worktree changes. Keep that diff separate from commit receipts.

Use `--exclude-through <base-tip-sha>` on incremental review to exclude imported base history. Use `--diff-file <patch>` on full PR review after matching the adapter snapshot's identity to the pinned review.

Follow [the leg contract](references/leg-contract.md) to finish preparation and record the inputs. Publish the shared context once before dispatching reviewers. Standalone reviews use the same contract for one leg.

## 2. Supply context to reviewers

Give each leg the same context, its skill name and its exact verdict path. Each reviewer owns its rubric and output.

Repeat preparation only if the scope or inputs change. On retry, reuse the context and supply a fresh output path.

Return the context directory and missing inputs to each caller. The caller owns its verdict and can request [verdict writing](../write-review-verdict/SKILL.md) separately.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow to human readers. Don't load it. Follow the steps above and regenerate the diagram when the workflow changes.
