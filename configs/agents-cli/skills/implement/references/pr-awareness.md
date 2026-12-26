# PR-label input, label resolution, per-PR loop, and branch recording

Use these `/implement` pre-flight steps only for a `PR-N` label or list. Plain `<task-ids>` runs follow the standard procedure.

Plans using the literal "Single PR." compatibility marker never receive PR-label arguments.

## Recognizing a PR-label arg

Unless the argument is `PR-N` or a comma-separated list of such labels, use `<task-ids>` mode (§1.1-§8). This includes bare numbers and numeric lists.

SKILL.md §1.3 already ran both DAG checkers before §2. Never repeat those checks when resolving labels.

## Resolving each PR-N label

Resolve each `PR-N` to its task IDs in argument order.

```bash
~/unix-utils/configs/agents-cli/scripts/read-plan-tasks.py pr-tasks <plan-file> <PR-N>
```

On exit 0, pass the comma-space list in `<task-ids>` format directly to §3.3's exact-match loop.
On exit 1 (unknown label) or exit 2 (usage or parse error), report the diagnostic and stop before dispatching tasks for that PR.

## Stack mode: merge or native (decided once, at §1.5)

Choose how to sync the stack once, immediately after resolving the labels.

- **`merge`** is the default. Merge parent branches into children to preserve append-only history per [`stacked-prs.md`](stacked-prs.md).
- **`native`** uses GitHub's public preview of stacked PRs. GitHub restacks and retargets branches by rebasing on the server.

Check the graph first, then the extension. Both must support `native`.

- Choose `merge` if any PR lists two or more parent PRs under `Dependencies` (legacy `Depends on`). Native stacks require a linear chain.
- For a linear chain, choose `native` if `gh stack --help` exits 0, confirming the `gh-stack` extension is installed. Otherwise choose `merge`.

**This decision uses the dependencies between PRs.** §1.2's gates in [`stacked-by-task.md`](stacked-by-task.md) separately check the dependencies between tasks within each PR.
A `Mode: merge` plan can deliver each PR as a linear stack of per-task layers. A native stack can omit per-task layers.

Write `Mode: <merge|native>` under `## PR Breakdown` in the plan. Edit inline as for `Branch:` and avoid duplicate lines on reruns.

Keep the same mode throughout the stack's lifetime. Later review fixes and post-merge syncs use this setting to follow [`stacked-prs.md`](stacked-prs.md).

- Never link `merge` branches into a native stack. Their merge commits make the history nonlinear.
- Never merge manually into `native` branches. A single merge commit breaks the required linear history.

Both modes use the same branch creation, `Branch:` recording, per-PR loop and fail-fast checks.
Only `native` adds a link step at the last PR's batch end per [`batch-end-pr-native-link.md`](batch-end-pr-native-link.md).

## State-file keying (§2.3 widened)

Use a separate state file per PR, keyed by `slug` and that PR's `pr_label`. Never use the entire label list or `slug` alone.

The pair distinguishes PRs of the same plan within a run and across worktrees.

Create every file upfront in SKILL.md §2.3. If PR-2 halts, PR-3's file still shows every task as `pending`, recording that work never started.

## Branch selection

Run [§3.1's task check](../SKILL.md#31-check-out-this-units-branch---once-here-by-the-orchestrator) even for roots and resumes. Only a new branch with parents needs the Git base check.

`need-git-checkout.py` (SKILL.md §3.1) checks parent PRs and any `Branch:` recorded by an earlier batch.

On `no`, commit on the current branch, `<feat_branch>`. Defer writing `Branch:` until "Branch recording" below.

A later PR then branches as `<feat_branch>-pr<N>`, never `<feat_branch>/pr<N>`, which git refuses while `<feat_branch>` exists.

On `yes`, follow [`pr-branch-creation.md`](pr-branch-creation.md) to create or resume the branch. Skip that file on `no`.

## Branch recording (the plan's `Branch:` clause)

Record every PR's branch once in its PR Breakdown entry at its batch-end push, whether checkout was necessary or not. Never record it at creation.

Read [`batch-end-pr-branch-record.md`](batch-end-pr-branch-record.md) only at §8.1 for the field format, sole writer and rerun rules.

## The per-PR loop and fail-fast

Each PR's own §3-§8 run scopes that PR's repo-green gate, quality-gate tail, and diff to only its own commits.

Resolve labels and decide checkout separately for each PR. Never repeat `implement/SKILL.md` §1.3's DAG check.

§2 creates entries for every PR upfront. Each PR's tasks precede its `N` batch-end reminders as calculated in §2.2.

When a PR fails and the run stops, later PR entries remain `pending`.

**Check after each PR's §8.** If only [publication is pending](failure-and-halt.md#pending-publication), follow that procedure for eligible local work. Otherwise require every task in the current PR to reach `[Done]` and the entire batch end to finish.

Require completion only for gates enabled in §1.2. Requiring a disabled gate to pass would block all later PRs.

Otherwise stop and report the batch's current state. Leave later PRs untouched. Create no branches and dispatch no tasks for them.

§5.3 prevents failed tasks from starting dependent tasks. This check also prevents a failed PR from starting the next PR.
A dependent with `reason: "blocked-upstream"` is terminal without `[Done]`, so it also halts the run here.
