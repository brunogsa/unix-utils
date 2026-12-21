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

Have the caller identify the repository, merge base, comparison start and reviewed commit.

Start a full review at the merge base and an incremental review at the previously reviewed commit. Reuse the caller's fixed intent and risk inputs.

For a standalone review without a pinned scope, run `resolve-base-ref.py` and require a valid HEAD and merge base.

A base-only request returns the validated base, common ancestor and reviewed commit.

Use the caller's verdict path if supplied. Otherwise use `verdict_<skill>_<branch>_<timestamp>.md` in the current directory. Pass the exact path to `/address-verdicts`.

Run `scripts/prepare-review-context.py --repo <root> --base-sha <merge-base> --start-sha <comparison-start> --reviewed-sha <head> --out-dir <run-dir>/context`.

Use `--working-tree` only when a standalone local skill or the final comment review explicitly covers tracked, uncommitted changes. Keep this diff separate from commit receipts.

For incremental reviews, use `--exclude-through <base-tip-sha>` to exclude history imported from the base branch. For full PR reviews, use `--diff-file <patch>` after verifying that the adapter's snapshot matches the pinned review.

Follow [the leg contract](references/leg-contract.md) to finish preparation and record the inputs. Share the context once before starting reviewers. A standalone review follows the same rules with one reviewer.

## 2. Supply context to reviewers

Give each reviewer the same context, its skill name and its exact verdict path. Each reviewer applies its own criteria and writes its own result.

Repeat preparation only if the scope or inputs change. On retry, reuse the context and supply a fresh output path.

Return the context directory and missing inputs to each caller. The caller owns its verdict and can request [verdict writing](../write-review-verdict/SKILL.md) separately.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow to human readers. Don't load it. Follow the steps above and regenerate the diagram when the workflow changes.
