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

The [preparation script](scripts/prepare-review-context.py) writes the comparison files. See the [tests](scripts/tests/) for supported inputs.

Have the caller identify the repository, merge base, comparison start and reviewed commit.

Start a full review at the merge base and an incremental review at the previously reviewed commit. Reuse the caller's fixed intent and risk inputs.

For a standalone review without a pinned scope, run `resolve-base-ref.py` and require a valid HEAD and merge base.

A base-only request returns the validated base, common ancestor and reviewed commit.

Use the caller's verdict path if supplied. Otherwise use `verdict_<skill>_<branch>_<timestamp>.md` in the current directory. Pass the exact path to `/address-verdicts`.

Run `scripts/prepare-review-context.py --repo <root> --base-sha <merge-base> --start-sha <comparison-start> --reviewed-sha <head> --out-dir <run-dir>/context`.

Use `--working-tree` only when a standalone local skill or the final comment review explicitly covers tracked, uncommitted changes. Keep this diff separate from commit receipts.

For incremental reviews, use `--exclude-through <base-tip-sha>` to exclude history imported from the base branch. For full PR reviews, use `--diff-file <patch>` after verifying that the adapter's snapshot matches the pinned review.

Share the context once before starting reviewers. A standalone review follows the same rules with one reviewer.

### Required files and evidence

- Give each reviewer the same pinned repository root and context directory. Require `context.json` to identify the merge base, comparison start, reviewed commit and snapshot mode.

- Require `diff.patch`, `changed-paths.txt` with both sides of renames, `commit-messages.txt`, and `base-rules.md`. Record missing artifacts explicitly.

- Pass the resolved intent, docs, focus, risk tier, and evidence inventory when applicable. Reuse the PR snapshot and CI evidence from the adapter.

- Give the assigned tasks, Scout export and metrics to the active reviewers who use them.

### Shared checks and permissions

- Before starting reviewers, use [proof-review](../proof-review/SKILL.md) to complete shared checks and establish baselines. Supply the results and explain any missing outputs.

- Run `/check-doc-format comments --skip-unknown` once on the source paths under local review. Send the result or failure to the documentation reviewer.

  For PR reviews, mark this check unavailable unless an approved local fallback authorizes it in the separate test clone. The check can load a project dependency.

- For PRs, workers use trusted tools to read Git objects, metadata, source and prepared evidence.

  Only the coordinator may run checks permitted by the [local fallback](../pr-review/SKILL.md). Run them in a separate test clone.

- A working-tree diff needs separate evidence for uncommitted edits.

## 2. Supply context to reviewers

Give each reviewer the same context, its skill name and its exact verdict path. Each reviewer applies its own criteria and writes its own result.

Repeat preparation only if the scope or inputs change. On retry, reuse the context and supply a fresh output path.

Return the context directory and missing inputs to each caller. The caller owns its verdict and can request [verdict writing](../write-review-verdict/SKILL.md) separately.

### Reviewer responsibilities

- Each worker applies one set of review criteria to the assigned scope. Read the source to verify possible findings. Record gaps in the evidence for the coordinator.

- Write the complete [Markdown verdict](../write-review-verdict/SKILL.md) at the assigned path, including a no-findings result when appropriate. Return the path and count.

- Report-only workers leave the source and GitHub untouched and never ask other agents to review the work.

- Preserve the existing routing tags `[auto-review]`, `[refactor]`, `[test-sdd]`, `[metrics]`, and `[scout]`. Place any specialist source tag after the routing tag.

  A behavior change uses `[auto-review]`. A structure-only suggestion uses `[refactor]`.

- Treat missing or malformed results as incomplete reviews. Reuse all preparation on retry. For another judgment, use a separate output path and the same completed evidence.

## 3. Validate findings

Assign one owner to each underlying defect. Correctness owns runtime failures, testing owns weak tests, security owns secret exposure, and refactor owns unnecessary wrappers.

One reviewer's measurements can support another reviewer's finding. Merge similar symptoms at different sites only when a single fix addresses them.

Validate the proposed findings once using the [shared rubric](../write-review-verdict/SKILL.md). Record each rejection and its reason.

## Workflow diagram

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow to human readers. Don't load it. Follow the steps above and regenerate the diagram when the workflow changes.
