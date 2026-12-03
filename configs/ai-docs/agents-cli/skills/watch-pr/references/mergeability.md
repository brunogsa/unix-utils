# Verify and update the PR branch

Use the watched repo as the base repository. Before thread or CI work, read
`headRepository`, `headRepositoryOwner`, `headRefName`, `headRefOid`,
`baseRefName`, `baseRefOid`, `state`, `mergeable` and `mergeStateStatus`
with `gh pr view --repo <base-repo> --json`. Process stacks from their lowest
watched layer upward. After a lower layer pushes, fetch its current head
before inspecting a child.

For an unmerged stack, handle the lowest unmerged layer until it needs only
human action before starting work on the next layer.

Use `classify_mergeability` in `scripts/classify-checks.py`. An unknown
result is pending. Treat GitHub's `BEHIND` status as a required base update
and `CONFLICTING` or `DIRTY` as a conflict.

Read GitHub's [merge state definitions](https://docs.github.com/en/graphql/reference/pulls)
and [branch-update rules](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches).
Other merge blockers, including draft status, approvals, and conversation
resolution, can coexist with a mergeable branch. Report confirmed human
actions separately from branch mergeability.

## Updating the branch

1. In the watch clone, fetch the exact PR head and base from their respective
   repositories. Verify their SHAs against the live PR before merging.
   When the live base is already an ancestor locally and GitHub still says
   an update is required, wait for fresh mergeability.

2. Merge the pinned base into the checked-out PR head without rewriting
   history. Resolve any conflicts, verify the resolution with focused checks,
   and apply the [test guard](push-and-conflicts.md#the-test-guard) to the
   watch-authored hunks. Confirm both pinned SHAs are ancestors of the result.
   If unable to resolve or verify the merge safely, abort it. Report
   `conflicts with base` for an unresolved initial base conflict and use the
   [call-failure rules](poll-call-failures.md) for other failures.

3. Before pushing, verify the live head and base still match the inputs.
   If either moved, discard the unpublished attempt and repeat preflight
   from the new refs. Tag the merge commit as a watch commit and use the
   guarded plain [push](push-and-conflicts.md) to the PR's original head
   repository and ref. Read back the published head.
   Record the merge for the final fix-commit review. The update spends no
   fix round and uses the same deadline as other watch pushes.

After a push, discard all earlier thread and check results for that PR.
Confirm the branch is mergeable on the new head before proceeding.
