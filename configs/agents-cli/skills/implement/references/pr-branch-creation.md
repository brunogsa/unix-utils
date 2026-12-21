# Creating a PR's branch when a checkout is needed

When `need-git-checkout.py` prints `yes`, create or adopt the PR branch below. [PR awareness](pr-awareness.md) owns the checkout decision and the no-branch path.

## Resolving the branch name, and adopting one that already exists

On `yes`, resolve `<pr_branch>` before dispatch.

```bash
~/.claude/skills/implement/scripts/get-pr-branch-name.py <PR-N>
```

- It prints `<feat_branch>-pr<N>`, where `<feat_branch>` is the current branch stripped of a trailing `-t<digits>`, then of a trailing `-pr<digits>` or `/pr<digits>`.

  - Removing `-t<digits>` handles stacked runs where HEAD points to the previous PR's topmost layer per [`stacked-by-task.md`](stacked-by-task.md).

- The `-` separator, never `/`, keeps a later PR's branch from nesting under `<feat_branch>`.

  - Git refuses `refs/heads/<feat_branch>/pr<N>` while `refs/heads/<feat_branch>` exists, locally and on the remote, and a root PR that took the `no` path pushed `<feat_branch>` itself.

- **Check for an existing branch first** with `git rev-parse --verify --quiet <pr_branch>`.

  - An earlier run may have halted at §5.5 after creating this branch. Clearing the halt requires a fresh `/implement` invocation of the same PR.

  - If the branch exists, run `git checkout <pr_branch>` without `-b` and skip all steps below.

  - The dependency check already passed when the branch was created. For a branch with multiple parents, it checked ancestry against every parent.

## Creating the branch - zero, one, or many parents

- For a new branch, count the parents in the PR Breakdown's `Depends on:` field.

  - **Zero parents** (a second independent root reached after an earlier PR's batch already ran) → branch explicitly from §1.2's base branch: `git checkout -b <pr_branch> <base-branch>`.

    - Never use current HEAD. It may point to an unrelated PR's tip.

    - The confirmed base is often the remote-tracking ref `origin/main`, and git then makes it the new branch's upstream.

    - The batch-end push with `-u` resets the upstream to the PR branch's own remote copy.

    - No parent to guard against or record.

  - **Exactly one parent** → resolve the parent's branch name from column 4 of `/read-plan-tasks pr-breakdown <plan-file>`, the field `check-pr-dependencies-ready.py` checks for ancestry.

    - `git checkout -b <pr_branch> <parent-branch>` - explicit base ref, same as the "Zero parents" bullet, never bare HEAD.

    - HEAD may point to a sibling PR's tip that still descends from the parent.

      - After PR-1 and then PR-2, HEAD points to PR-2. A PR depending only on PR-1 would inherit PR-2's commits if branched from HEAD.

    - Run the dependency guard against the new branch's HEAD.

      ```bash
      ~/.claude/skills/implement/scripts/check-pr-dependencies-ready.py <plan-file> <PR-N> <worktree-path>
      ```

    The guard blocks dispatch if the parent's PR Breakdown entry lacks `Branch:`. It accepts no alternative ancestry source.

    Under "The per-PR loop and fail-fast" in [`pr-awareness.md`](pr-awareness.md), this PR starts only after its parent completes the entire batch.
    Only the parent's §8 push writes its `Branch:` clause per [`batch-end-pr-branch-record.md`](batch-end-pr-branch-record.md).

      The check also rejects a wrong base when HEAD includes a non-merge commit absent from every parent branch.

    On exit 1, report stderr verbatim and stop before dispatching tasks for this PR. Never retry.

    Before stopping, discard the half-built branch as in the diamond case below. Run `git checkout <parent-branch>` then `git branch -d <pr_branch>`.

    When `-d` refuses an unmerged branch, ask the user, since the guard blocks `-D`. Under `--auto`, stop with an error naming that question (`discard the half-built branch`) and ask nothing.

    On exit 2 (usage or parse error), report the diagnostic and discard the branch the same way.

    Exit 0 → dispatch this PR's tasks.

  - **Two or more parents** (diamond dependency) → resolve each parent's branch name from its own PR Breakdown entry first, in the order listed in `Depends on:`.

    - Read it from column 4 of `/read-plan-tasks pr-breakdown <plan-file>`, as in the single-parent case.

    - `git checkout -b <pr_branch> <first-listed-parent-branch>` - explicit base ref, same as the "Zero parents" bullet, never bare HEAD.

    - Then, for each remaining parent in listed order: `git merge <parent-branch> -m "Merge <parent-label> into <PR-N>"`.

      - `/implement` must resolve any conflict without involving the user.

      - Read the conflict markers, reconcile the intent behind both sides, then `git add` the resolved paths.

      - Close out the merge with `git commit -q -m "Merge <parent-label> into <PR-N>" -m "Co-Authored-By: <model> <noreply@anthropic.com>"`, never a bare `git commit`.

      - A bare `git commit` opens `$EDITOR` on `MERGE_MSG`. This run lacks a TTY, so the command would hang or fail.

      - The guard also refuses `--no-edit`, so the message goes in `-m`.

      - Never `git merge --abort`, never a blind `-X ours`/`-X theirs`, never an interactive handoff.

      - Both branches are `/implement`-authored PRs from the same plan, so no independent human work is at risk.

    - After merging every parent, run the dependency guard exactly once against the merged HEAD.

      ```bash
      ~/.claude/skills/implement/scripts/check-pr-dependencies-ready.py <plan-file> <PR-N> <worktree-path>
      ```

      The ancestry check (`git merge-base --is-ancestor <parent_branch> HEAD`) cannot pass for later parents before you merge their commits, even if every parent is Done.

      On exit 1, report stderr verbatim and stop before dispatching tasks for this PR.
      Before stopping, run `git checkout <first-listed-parent-branch>` then `git branch -d <pr_branch>` to discard the half-built branch.
      If `-d` refuses an unmerged branch, ask the user because the guard blocks `-D`. Under `--auto`, stop with an error naming that question without asking.

      A later run could adopt a leftover branch and dispatch tasks against a parent that failed validation. A rerun repeats checkout, merges and conflict resolution.

      On exit 2 (usage or parse error), report the diagnostic and discard the branch the same way. On exit 0, dispatch this PR's tasks.
