# Creating a PR's branch when a checkout is needed

Read this only when `need-git-checkout.sh` printed `yes` for this PR - [`pr-awareness.md`](pr-awareness.md) owns that question and the `no` path, where no branch is ever created.

It covers resolving `<pr_branch>`, the existing-branch check for a branch already present, and the zero-parent / single-parent / diamond branch-creation cases with their dependency guards.

## Resolving the branch name, and adopting one that already exists

**Prints `yes`** → resolve this PR's branch name, `<pr_branch>`, before dispatching:

```bash
~/.claude/skills/implement/scripts/get-pr-branch-name.py <PR-N>
```

- It prints `<feat_branch>-pr<N>`, where `<feat_branch>` is the current branch stripped of a trailing `-t<digits>`, then of a trailing `-pr<digits>` or `/pr<digits>`.

  - The `-t<digits>` strip resolves a later PR on a stacked run ([`stacked-by-task.md`](stacked-by-task.md)), where HEAD sits on the previous PR's topmost layer.

- The `-` separator, never `/`, keeps a later PR's branch from nesting under `<feat_branch>`.

  - Git refuses `refs/heads/<feat_branch>/pr<N>` while `refs/heads/<feat_branch>` exists, locally and on the remote, and a root PR that took the `no` path pushed `<feat_branch>` itself.

- **Existing-branch check, first**: `git rev-parse --verify --quiet <pr_branch>`.

  - A branch can legitimately already exist here: an earlier run halted (§5.5) with this PR's branch already created, and there is no resume path.

  - Clearing that halt means a fresh `/implement` re-invocation of this same PR.

  - Branch already exists → `git checkout <pr_branch>` (plain, no `-b`) and skip every step below.

  - The guard already passed when the branch was first created, so re-running it on an adopted branch is redundant.

  - This holds for an adopted diamond branch too: its guard already validated ancestry against every parent.

## Creating the branch - zero, one, or many parents

- Branch doesn't exist yet (first time through) → count `PR-N`'s parents from its PR Breakdown entry's `Depends on:` field (already open from §1.1):

  - **Zero parents** (a second independent root reached after an earlier PR's batch already ran) → branch explicitly from §1.2's base branch: `git checkout -b <pr_branch> <base-branch>`.

    - Never from current HEAD - HEAD may sit at an unrelated PR's tip.

    - The confirmed base is often the remote-tracking ref `origin/main`, and git then makes it the new branch's upstream.

    - The batch-end `git push -u origin <pr_branch>` resets the upstream to the branch's own remote copy, so no push targets `main`.

    - No parent to guard against or record.

  - **Exactly one parent** → resolve the parent's branch name from column 4 of `parse-pr-breakdown.sh <plan-file>`, the field `check-pr-dependencies-ready.sh`'s own `branch_for_pr()` uses.

    - `git checkout -b <pr_branch> <parent-branch>` - explicit base ref, same as the "Zero parents" bullet, never bare HEAD.

    - Never from current HEAD - HEAD may sit at a sibling PR's tip that still descends from the parent.

      - A plan chain PR-1 → PR-2 run in order leaves HEAD on PR-2's tip, so a PR depending only on PR-1 cut from HEAD would carry PR-2's commits.

    - Then the dependency guard, against the new branch's HEAD:

      ```bash
      ~/.claude/skills/implement/scripts/check-pr-dependencies-ready.sh <plan-file> <PR-N> <worktree-path>
      ```

    The guard's own `branch_for_pr()` hard-requires the parent's PR Breakdown entry to already carry a `Branch:` field - no fallback ancestry source, absence is always a hard block. That precondition always holds here.

    The stop predicate ([`pr-awareness.md`](pr-awareness.md)'s "The per-PR loop and fail-fast") starts this PR only after the parent's whole batch completed. That batch's §8 push is the sole writer of the parent's `Branch:` clause ([`batch-end-pr-branch-record.md`](batch-end-pr-branch-record.md)).

    The guard also blocks when HEAD carries a non-merge commit from none of the parent branches, so a branch cut from the wrong base never passes.

    Exit 1 surfaces the script's own stderr diagnostic verbatim and stops before dispatching any of this PR's tasks; do not retry.

    Discard the half-built branch before stopping: `git checkout <parent-branch>` then `git branch -d <pr_branch>`, for the same reason as the diamond case below.

    When `-d` refuses an unmerged branch, ask the user, since the guard blocks `-D`. Under `--auto`, stop with an error naming that question (`discard the half-built branch`) and ask nothing.

    Exit 2 (usage/parse error) surfaces the same way, discarding the branch identically.

    Exit 0 → dispatch this PR's tasks.

  - **Two or more parents** (diamond dependency) → resolve each parent's branch name from its own PR Breakdown entry first, in the order listed in `Depends on:`.

    - Read it from column 4 of `parse-pr-breakdown.sh <plan-file>`, as in the single-parent case.

    - `git checkout -b <pr_branch> <first-listed-parent-branch>` - explicit base ref, same as the "Zero parents" bullet, never bare HEAD.

    - Then, for each remaining parent in listed order: `git merge <parent-branch> -m "Merge <parent-label> into <PR-N>"`.

      - A conflict here is resolved by `/implement` itself, never surfaced to the user.

      - Read the conflict markers, reconcile the intent behind both sides, then `git add` the resolved paths.

      - Close out the merge with `git commit -q -m "Merge <parent-label> into <PR-N>" -m "Co-Authored-By: <model> <noreply@anthropic.com>"`, never a bare `git commit`.

      - A bare `git commit` opens `$EDITOR` on the pending `MERGE_MSG`, and this run has no TTY - it would hang or error.

      - The guard also refuses `--no-edit`, so the message goes in `-m`.

      - Never `git merge --abort`, never a blind `-X ours`/`-X theirs`, never an interactive handoff.

      - Both branches are `/implement`-authored PRs from the same plan, so no independent human work is at risk.

    - Only once every parent is merged in, call the dependency guard exactly once, against the now-merged HEAD:

      ```bash
      ~/.claude/skills/implement/scripts/check-pr-dependencies-ready.sh <plan-file> <PR-N> <worktree-path>
      ```

      Its ancestry check (`git merge-base --is-ancestor <parent_branch> HEAD`) cannot pass for the second and later parents until their commits land via merge. Calling it earlier would always fail, even when every parent is Done.

      Exit 1 surfaces the script's own stderr diagnostic verbatim and stops before dispatching any of this PR's tasks. Discard the half-built branch before stopping: `git checkout <first-listed-parent-branch>` then `git branch -d <pr_branch>` (when `-d` refuses an unmerged branch, ask the user, since the guard blocks `-D`; under `--auto`, stop with an error naming that question and ask nothing).

      A left-over branch would let a later re-invocation's existing-branch check adopt it - silently dispatching tasks on a parent that never actually passed. Nothing is lost: a re-run redoes the same checkout, merges, and conflict resolution.

      Exit 2 (usage/parse error) surfaces the same way, discarding the branch identically. Exit 0 → dispatch this PR's tasks, same as any other PR.
