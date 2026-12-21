# Review leg contract

## Preparation

- Give each reviewer the same pinned repository root and context directory. Require `context.json` to identify the merge base, comparison start, reviewed commit and snapshot mode.

- Require `diff.patch`, `changed-paths.txt` with both sides of renames, `commit-messages.txt`, and `base-rules.md`. Record missing artifacts explicitly.

- Pass the resolved intent, docs, focus, risk tier, and evidence inventory when applicable. Reuse the PR snapshot and CI evidence from the adapter.

- Give the assigned tasks, Scout export and metrics to the active reviewers who use them.

- Before starting reviewers, use [proof-review](../../proof-review/SKILL.md) to complete shared checks and establish baselines. Supply the results and explain any missing outputs.

- Run `/check-doc-format comments --skip-unknown` once on the source paths under local review. Send the result or failure to the documentation reviewer.

  For PR reviews, mark this check unavailable unless an approved local fallback authorizes it in the separate test clone. The check can load a project dependency.

- For PRs, workers use trusted tools to read Git objects, metadata, source and prepared evidence.

  Only the coordinator may run checks permitted by the [local fallback](../../pr-review/SKILL.md). Run them in a separate test clone.

- A working-tree diff needs separate evidence for uncommitted edits.

## Dispatch and return

- Each worker applies one set of review criteria to the assigned scope. Read the source to verify possible findings. Record gaps in the evidence for the coordinator.

- Write the complete [Markdown verdict](../../write-review-verdict/SKILL.md) at the assigned path, including a no-findings result when appropriate. Return the path and count.

- Report-only workers leave the source and GitHub untouched and never ask other agents to review the work.

- Preserve the existing routing tags `[auto-review]`, `[refactor]`, `[test-sdd]`, `[metrics]`, and `[scout]`. Place any specialist source tag after the routing tag.

  A behavior change uses `[auto-review]`. A structure-only suggestion uses `[refactor]`.

- Treat missing or malformed results as incomplete reviews. Reuse all preparation on retry. For another judgment, use a separate output path and the same completed evidence.

## Shared validation

Assign one owner to each underlying defect. Correctness owns runtime failures, testing owns weak tests, security owns secret exposure, and refactor owns unnecessary wrappers.

One reviewer's measurements can support another reviewer's finding. Merge similar symptoms at different sites only when a single fix addresses them.

Validate the proposed findings once using the [shared rubric](../../write-review-verdict/SKILL.md). Record each rejection and its reason.
