# Resolve PR labels and verify branches

Use these `/implement` pre-flight steps only for a `PR-N` label or list. Plain `<task-ids>` runs follow the standard procedure.

Plans using the literal "Single PR." compatibility marker never receive PR-label arguments.

## Recognizing a PR-label arg

Unless the argument is `PR-N` or a comma-separated list of such labels, use `<task-ids>` mode (§1.1-§8). This includes bare numbers and numeric lists.

Use the [validated plan](../SKILL.md) for all labels. Validate a changed graph again before scheduling.

## Resolving each PR-N label

Resolve each `PR-N` to its task IDs in argument order.

```bash
~/unix-utils/configs/agents-cli/scripts/read-plan-tasks.py pr-tasks <plan-file> <PR-N>
```

On exit 0, pass the comma-space list in `<task-ids>` format directly to §3.3's exact-match loop.
On exit 1 (unknown label) or exit 2 (usage or parse error), report the diagnostic and stop before dispatching tasks for that PR.

## Stack mode: merge or native (decided once, at §1.5)

After resolving labels, honor an approved merge-mode override on every projection and resume. Verify it before dispatch. Otherwise preserve the recorded mode on resume and use automatic selection for a new stack.

- **`merge`** is the default. Merge parent branches into children to preserve append-only history per [`stacked-prs.md`](stacked-prs.md).
- **`native`** uses GitHub's public preview of stacked PRs. GitHub restacks and retargets branches by rebasing on the server.

Check the graph first, then the extension. Both must support `native`.

- Choose `merge` if any PR lists two or more parent PRs under `Dependencies` (legacy `Depends on`). Native stacks require a linear chain.
- For a linear chain, choose `native` if `gh stack --help` exits 0, confirming the `gh-stack` extension is installed. Otherwise choose `merge`.

**Choose the mode from the dependencies between PRs.** [Section 1.2](stacked-by-task.md) checks dependencies between tasks within each PR. A `Mode: merge` plan can deliver a unit as a linear stack of task PRs. Native stacks can keep each unit in one PR.

Write `Mode: <merge|native>` under `## PR Breakdown` in the plan. Edit inline as for `Branch:` and avoid duplicate lines on reruns.

Keep the same mode throughout the stack's lifetime. Later review fixes and post-merge syncs use this setting to follow [`stacked-prs.md`](stacked-prs.md).

- Never link `merge` branches into a native stack. Their merge commits make the history nonlinear.
- Never merge manually into `native` branches. A single merge commit breaks the required linear history.

Only merge mode allows concurrent PR branches. Keep native stacks and explicit `--stacked-by-task` runs sequential. Only native mode adds a [link step](batch-end-pr-native-link.md) at the last PR's batch end.

## State-file keying (§2.3 widened)

Use a separate state file per PR, keyed by `slug` and that PR's `pr_label`. Never use the entire label list or `slug` alone.

The pair distinguishes PRs of the same plan within a run and across worktrees.

Create every file upfront. One coordinator serializes all updates, so two completions cannot replace each other's state.

## Branch selection

Run [the unit task check](../SKILL.md#31-check-out-this-units-branch---once-here-by-the-orchestrator) before checkout or dispatch, including roots and resumes. Consult `need-git-checkout.py` for the branch choice. A `no` identifies a root that can use the current feature branch for naming. Coordinated runs always need an unoccupied destination. Never take over a checked-out branch.

Give each new root its own branch on the verified base. Resolve a new name with `get-pr-branch-name.py`. Never take an unrelated branch's HEAD. Have [git-worktrees](../../git-worktrees/SKILL.md) isolate each assignment. Keep the coordinator's branch record separate from the plan until the push.

Check all parent results and exact local and pushed tips against their recorded branches and draft targets. Require every landed change on the refreshed base. A deleted branch alone proves nothing. Verify external and ordering prerequisites separately.

Use the first remaining open parent's recorded branch as the checkout and draft base. Without an open parent, target the verified base branch. Merge additional required open parents in order only into a new child. Disclose their changes in its diff.

Before editing a new branch, run the guard in the prepared checkout. Preserve the checkout and hold on conflict or failure.

```bash
~/.claude/skills/implement/scripts/check-pr-dependencies-ready.py <plan-file> <PR-N> <worktree-path>
```

On resume, verify the original pre-edit base and ancestry against the current plan. Check the child's own commits and diff separately. Reuse only the matching branch and draft. Never replay parent merges or run the fresh-branch guard against a child's own commits.

## Branch recording (the plan's `Branch:` clause)

Record the unit branch once at its final batch-end push, even if checkout was unnecessary. Keep dependent units waiting while any layer remains queued.

Read [`batch-end-pr-branch-record.md`](batch-end-pr-branch-record.md) only at §8.1 for the field format, sole writer and rerun rules.

## Check each parent before releasing a child

Scope each unit's gates, diff and delivery report to its own base and commits. Wait for each required parent to complete its tasks and batch end, including every enabled gate. A pushed branch or early PR marker alone cannot release a child.

When access alone blocks publication, follow [pending publication](failure-and-halt.md#pending-publication) for eligible local work. Keep required remote checks in place.

Hold failed PRs and their descendants. Recheck other authorized work on each completion and capacity change. In merge mode, continue independent PRs. Never merge an unrelated branch into the child.
