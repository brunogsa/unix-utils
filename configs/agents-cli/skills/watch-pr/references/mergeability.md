# Verify and update the PR branch

Treat the watched repo as the base. Before threads or CI, read `headRepository`, `headRepositoryOwner`, `headRefName`, `headRefOid`, `baseRefName`, `baseRefOid`, `state`, `mergeable` and `mergeStateStatus` with `gh pr view --repo <base-repo> --json`.

Start each stack at the lowest watched layer. After a push to a lower layer, fetch its current head before inspecting a child.

Finish work on the lowest unmerged layer before starting the next. Move on when only human action remains.

Use `classify_mergeability` in `scripts/classify-checks.py`. Treat an unknown result as pending. GitHub's `BEHIND` requires a base update. Either `CONFLICTING` or `DIRTY` means there is a conflict.

Read [merge state definitions](https://docs.github.com/en/graphql/reference/pulls) and [branch-update rules](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).

Even when branches can merge, draft status, missing approvals or unresolved conversations may block the PR. Report confirmed actions for humans separately from branch mergeability.

## Updating the branch

1. In the watch clone, fetch the exact PR head and base from their respective repositories. Verify their SHAs against the live PR before merging.

   If the live base is already an ancestor locally but GitHub still requires an update, wait for GitHub to refresh the merge status.

2. Merge the pinned base into the checked-out PR head without rewriting history. Resolve conflicts and verify the resolution with focused checks.

   Apply the [test guard](push-and-conflicts.md#the-test-guard) to changes the watch made. Confirm that both pinned SHAs are ancestors of the result.

   Abort if you cannot resolve or verify the merge safely. Report `conflicts with base` for an unresolved initial base conflict. Follow the [call-failure rules](poll-call-failures.md) for other failures.

3. Before pushing, check that the live head and base still match. If either changed, discard the unpublished attempt and repeat the checks with the new refs.

   Mark the merge commit as a watch commit. Use the guarded plain [push](push-and-conflicts.md) to the PR’s original head repository and ref. Read back the published head.

   Record the merge for the final review of fix commits. This update uses no fix round and has the same deadline as other watch pushes.

After a push, discard all earlier thread and check results for that PR. Confirm the branch is mergeable on the new head before proceeding.
