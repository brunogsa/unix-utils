# Review leg contract

## Preparation

- Give every leg the pinned repo root and context directory. Require `context.json` to identify the merge base, comparison start, reviewed commit and snapshot mode.

- Require `diff.patch`, `changed-paths.txt` with both sides of renames, `commit-messages.txt`, and `base-rules.md`. Record missing artifacts explicitly.

- Pass the resolved intent, docs, focus, risk tier, and evidence inventory when applicable. Reuse the PR snapshot and CI evidence from the adapter.

- Supply the scoped tasks, Scout export and metrics to their enabled legs.

- Before dispatch, complete shared checks and baselines through [proof-review](../../proof-review/SKILL.md). Supply the results and explain any missing outputs.

- Run `/check-doc-format comments --skip-unknown` once over the locally reviewed source paths. Give the result or failure to the docs leg.

  For PR reviews, mark this check unavailable unless an approved local fallback authorizes it in the separate test clone. The check can load a project dependency.

- For PRs, workers use trusted tools to read Git objects, metadata, source and prepared evidence.
  Only the coordinator runs checks permitted by the [local fallback](../../pr-review/SKILL.md). Run them in a separate test clone.

- A working-tree diff needs separate evidence for uncommitted edits.

## Dispatch and return

- The assigned worker runs one rubric on the supplied scope. Read source to verify candidates. Record evidence gaps for the coordinator.

- Write the complete [Markdown verdict](../../write-review-verdict/SKILL.md) at the assigned path, including a no-findings result when appropriate. Return the path and count.

- Report-only workers leave source and GitHub untouched and dispatch no nested reviewers.

- Preserve the existing routing tags `[auto-review]`, `[refactor]`, `[test-sdd]`, `[metrics]`, and `[scout]`. Place any specialist source tag after the routing tag.

  A behavior change uses `[auto-review]`. A structure-only suggestion uses `[refactor]`.

- Missing or malformed outputs are incomplete reviews. A retry reuses all preparation. A repeated judgment uses its own output path and the same completed evidence.

## Shared validation

Assign one owner to each underlying defect. Correctness owns runtime failures, testing owns weak tests, security owns secret exposure, and refactor owns unnecessary wrappers.

One reviewer's measurements can support another reviewer's finding. Merge similar symptoms at different sites only when a single fix addresses them.

Validate the candidate set once using the [shared rubric](../../write-review-verdict/SKILL.md). Record each rejection and its reason.
