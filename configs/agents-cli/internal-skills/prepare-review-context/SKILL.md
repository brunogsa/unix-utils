---
name: prepare-review-context
description: "Pin a repository comparison and write reusable review inputs to the caller’s context directory. Use for standalone or coordinated review."
user-invocable: false
---

# Prepare review context

Return the pinned comparison, report path and missing inputs to the caller. The coordinator prepares evidence and dispatches reviewers after this skill returns.

Pin the assignment under [reviewer standards](../../skills/reviewer-standards/SKILL.md). Keep prior findings and repair evidence with the comparison.

## Reuse a prepared context

If the caller supplies a prepared context directory, read its receipts. Compare the repository, comparison range and working-tree policy with the requested scope.

Return the existing directory, any caller-supplied report path and any missing or mismatched inputs. Stop here so every reviewer sees the same snapshot even if HEAD moves.

The caller handles any required preparation.

## 1. Prepare the review context

The [preparation script](scripts/prepare-review-context.py) writes the comparison files. See the [tests](scripts/tests/) for supported inputs.

Have the caller identify the repository, merge base, comparison start and reviewed commit.

Start a full review at the merge base and an incremental review at the previously reviewed commit. Reuse the caller's fixed intent and risk inputs.

For repairs, preserve original pins and context. Compare the previous reviewed revision to the repaired revision in a separate directory. Keep the current full diff for context.

For a standalone review without a pinned scope, run `resolve-base-ref.py` and require a valid HEAD and merge base.

A base-only request returns the validated base, common ancestor and reviewed commit.

Use the caller's report path if supplied. Otherwise use `review_<skill>_<branch>_<timestamp>.md` in the current directory. Pass the exact path to `/address-verdicts`.

Run `scripts/prepare-review-context.py --repo <root> --base-sha <merge-base> --start-sha <comparison-start> --reviewed-sha <head> --out-dir <run-dir>/context`.

Use `--working-tree` only when a standalone local skill or the final comment review explicitly covers tracked, uncommitted changes. Keep this diff separate from commit receipts.

For separate incremental requests, use `--exclude-through <base-tip-sha>` to exclude imported base history. Include all changes since the prior revision when verifying repairs.

For full PR reviews, use `--diff-file <patch>` after verifying that the adapter's snapshot matches the pinned review.

Return the comparison files and report path. Stop here, including when proof preparation requested the comparison.

## 2. Coordinator responsibilities

Share the context once before starting reviewers. A standalone review follows the same rules with one reviewer.

### Required files and evidence

- Give each reviewer the same pinned repository root and context directory. Require `context.json` to identify the merge base, comparison start, reviewed commit and snapshot mode.

- Require `diff.patch`, `changed-paths.txt` with both sides of renames, `commit-messages.txt`, and `base-rules.md`. Record missing artifacts explicitly.

- Pass the resolved intent, docs, focus, risk tier, and evidence inventory when applicable. Reuse the PR snapshot and CI evidence from the adapter.

- Give the assigned tasks, Scout export and metrics to the active reviewers who use them.

### Shared checks and permissions

- The coordinator completes shared checks and baselines once through [proof-review](../../skills/proof-review/SKILL.md) in preparation mode. Supply the results and explain any missing outputs.

- When testing review is selected, request [assertion evidence](../../skills/testing-review/SKILL.md) once for the pinned diff. Pass the result to every testing reviewer.

- Run `/check-doc-format comments --skip-unknown` once on the source paths under local review. Send the result or failure to the documentation reviewer.

  For PR reviews, mark this check unavailable unless an approved local fallback authorizes it in the separate test clone. The check can load a project dependency.

- For PRs, workers use trusted tools to read Git objects, metadata, source and prepared evidence.

  Only the coordinator may run checks permitted by the [local fallback](../../skills/pr-review/SKILL.md). Run them in a separate test clone.

- A working-tree diff needs separate evidence for uncommitted edits.

### Supply context to reviewers

Give each reviewer the same context, its skill name and its exact report path. Each reviewer applies its own criteria and writes its own result.

For [dispatch](../../formats/review-history.md#dispatch), extract unique paths from the delta's `changed-paths.txt`. Drop status columns. Include both rename paths and authorized working-tree edits. Hold incomplete comparisons.

Match changes, open IDs, repairs and affected callers to specialist criteria. Include overlaps and uncertain cases in `affected_reviewers`. Keep evidence for each exclusion.

Repeat preparation only if the scope or inputs change. On retry, reuse the context and supply a fresh output path.

### Reviewer responsibilities

- Each worker applies one set of review criteria to the assigned scope. Read the source to verify possible findings. Record gaps in the evidence for the coordinator.

- Follow the assigned mode even if the skill usually scans the whole branch. For `confirm`, compare the delta and IDs against your criteria.

  Cite current evidence for no impact. If impact is possible, complete the focused check in this round.

- Write the complete [Markdown report](../../formats/review-report.md) at the assigned path, including a no-findings result when appropriate. Return the path and count.

- Report-only workers leave the source and GitHub untouched and never ask other agents to review the work.

- Preserve the existing routing tags `[auto-review]`, `[refactor]`, `[test-sdd]`, `[metrics]`, and `[scout]`. Place any specialist source tag after the routing tag.

  A behavior change uses `[auto-review]`. A structure-only suggestion uses `[refactor]`.

- Treat missing or malformed results as incomplete reviews. Reuse all preparation on retry. For another judgment, use a separate output path and the same completed evidence.

### Finding ownership

Assign one owner to each underlying defect. Correctness owns runtime failures, testing owns weak tests, security owns secret exposure, and refactor owns unnecessary wrappers.

One reviewer's measurements can support another reviewer's finding. Merge similar symptoms at different sites only when a single fix addresses them.

For reviews using [write-review-report](../../skills/write-review-report/SKILL.md), the writer checks candidates, records rejections and validates the report. Quality-gate separately confirms findings and validates the merged report.

## Workflow diagram

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow to human readers. Don't load it. Follow the steps above and regenerate the diagram when the workflow changes.
