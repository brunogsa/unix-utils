# Updating the branch

1. In the watch clone, fetch the exact PR head and base from their respective repositories. Verify their SHAs against the live PR before merging.

   If the live base is already an ancestor locally but GitHub still requires an update, wait for GitHub to refresh the merge status.

2. Merge the pinned base into the checked-out PR head without rewriting history. Resolve conflicts and verify the resolution with focused checks.

   Apply the [test guard](push-and-conflicts.md#the-test-guard) to changes the watch made. Confirm that both pinned SHAs are ancestors of the result.

   Abort if you cannot resolve or verify the merge safely. Report `conflicts with base` for an unresolved initial base conflict. Follow the [call-failure rules](poll-call-failures.md) for other failures.

3. Before pushing, check that the live head and base still match. If either changed, discard the unpublished attempt and repeat the checks with the new refs.

   Mark the merge commit as a watch commit. Use the guarded plain [push](push-and-conflicts.md) to the PR’s original head repository and ref. Read back the published head.

   Record the merge for the final review of fix commits. This update uses no fix round and has the same deadline as other watch pushes.
