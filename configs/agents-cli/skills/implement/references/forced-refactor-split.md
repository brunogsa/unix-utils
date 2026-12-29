# Batch-end - split forced refactors out of the feature PR

Read this at [Finalize](../SKILL.md) §8.4. Step 2 applies even without a split.

## When it runs

Run only when `pr.wanted: true`. Split refactors into their own PR before Finalize opens any PR so none needs closing or retargeting.

- **Skip the split on every run without a PR**, including default-branch runs such as `unix-utils`. Keep forced refactors as commits in the batch.

- **Report the skip in the package** so the human knows the split never ran.

## Why it runs first in §8.4

- §8.2's metrics fixes can add `Gate: metrics` commits too, so the split must see the final tree.

- The split creates two branches and preserves the original feature branch. Finalize needs the replacement order before reconciling remote refs.

## Invocation

Run `scripts/split-forced-refactors.py` (next to this skill's `SKILL.md`) with these flags.

- Pass the repo root as `--repo` and the source target's branch as `--feature-branch`. Verify the saved base SHA is an ancestor of its gated head.

  - For a stacked parent, pass its final gated SHA as `--base`. Verify its local tip and the child's pinned base match.

  - For an external base, fetch origin and compare the live remote tip with the gated base SHA. Pass the matching SHA as `--base`.

  - Hold on uncertainty or drift and [refresh affected evidence](batch-end-review.md#gate-each-pr).

If repairs moved A from A0 to A1, split B at A1 even while `origin/A` remains at A0.

- The script puts refactors on `<feature-branch>a` and behavior changes on `<feature-branch>b`. For example, `PR1` splits into `PR1a` and `PR1b`.

  - Splitting a `b` branch again continues the letters, so `PR1b` splits into `PR1c` (refactors) and `PR1d` (behavior).

  - The script leaves the source branch in place. Exclude it from the replacement order.

- Use `--finding-out review_metrics-split_<branch>_<ts>.md` in CWD to record a conflict. Replace every `/` in `<branch>` with `-` so the write cannot fail on a missing subdirectory.

- `--plan <plan-file> --feature-pr <PR-N>` only on a PR-label run, because only then does the plan have a PR Breakdown for the script to extend.

  - The script then appends the refactor PR's entry, adds the feature PR's dependency on it, and points the feature PR's `**Branch**:` at the `b` branch.

The script runs only local Git commands. Push from the main session because only that session displays permission prompts.

## Outcomes

Read `outcome` in the JSON.

- **`kept`** - nothing to do, because the forced refactors are within 2 files and 64 changed lines, or a split already ran from this branch.

- **`moved`** - the refactor commits now sit on `refactor_branch` (the `a` branch), and the behavior commits were rebased onto it as `behavior_branch` (the `b` branch).

  - Save the [replacement order](batch-end-review.md#gate-each-pr) once and retain matching evidence on resume. `needs_push` lists only the two outputs. Earlier layers may also have gate fixes.

  - After [clearance](#reconcile-final-targets), follow [PR dispatch](batch-end-pr.md) for each replacement branch.

  - Base the `a` PR on the replaced target's parent and the `b` PR on the verified `a` branch.

  - Have the package list the moved commits and both new PRs, so the human reviews what left the feature PR.

- **`conflict`** - the script aborted the cherry-pick or rebase (`conflict_operation` names it). Keep the original gated order for step 2.

  - List the finding file in the package for the human, because the commits stay in the feature PR until someone resolves it.

## Reconcile final targets

Respect §8.1's `by-hand` skip. Before any Finalize push or PR dispatch, check the whole saved order against existing [publication authority](pending-publication.md#pending-publication), including on resume.

Under [supervision](../../../lib/supervision/publication_scope.py), `select_unit` pins one scope per task or ordinary unit. A split needs two authorized targets. If either lacks authorization, hold the chain before sending anything and report the unmatched targets. Never reuse a reservation, invent layer IDs or change authorization.

On the remote route, reconcile every surviving gated target once bottom-up. For A → Ba → Bb include changed A and exclude superseded B. Verify each remote parent against its pinned SHA before its child.

Skip matching remote heads. For absent heads or verified fast-forwards, the coordinator pushes the exact gated ref with [commit-standards](../../commit-standards/SKILL.md) and verifies the remote SHA.

Halt on divergence or uncertain inputs. For [pending publication](failure-and-halt.md#pending-publication), preserve the ordered targets and confirmed pushes. Resume by checking remote refs again. Follow [§8.1](../SKILL.md) for other failures.
