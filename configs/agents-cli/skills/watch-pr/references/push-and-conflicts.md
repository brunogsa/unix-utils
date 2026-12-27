# Pushing watch commits, merge conflicts and the test guard

Read this before the first fix, commit, push or merge and again before the next such action after compaction. Follow the [poll start checks](../SKILL.md#merges-left-in-progress) every poll.

Run every step in the watch clone described in [the polling instructions](../SKILL.md#clones-and-the-developers-working-tree). Never touch the developer's working tree.

## Contents

- Marking the watch's commits
- Pushing and a rejected push
- Conflicts the watch resolves
- Conflicts the watch cannot resolve
- The test guard

## Marking the watch's commits

- Include the trailer line `Generated-By: watch-pr` in every commit the watch writes.
  - This covers fix commits, conflict-merge commits, cherry-picks and every commit an address-pr-comments run inside the watch makes.

  - When counting problems that slipped through a fix, the trailer distinguishes the watch's commits from the developer's.

- Pass the trailer to `address-pr-comments` so its workers include it in their commits. Verify it before publishing. Keep the verified commit hashes used in the review and reply drafts.
  - Keep the address-pr-comments marker too so both workflows can identify the commit.

  - Never amend a commit already pushed.

- Never put the trailer on a commit the developer or a teammate wrote, such as one merged in from origin.

## Pushing and a rejected push

- Push from the watch's clone using the [fast-forward push form](../../commit-standards/SKILL.md).
  - Recheck authority, live refs, deadline and allowances before every attempt. Save intended SHAs and compare remote history on resume to avoid duplicate pushes.

- When origin rejects the push because the remote branch moved, fetch, check the anchor and merge an intact branch. Refresh affected evidence and exact drafts before retrying.
  - A force push or rebase would erase the commit a teammate pushed after the watch's last fetch.

  - For example, a teammate pushes after the last fetch and origin rejects the fix. Merge origin's branch and push without force to keep the teammate's commit.

- Preserve [review history](review-threads.md#saving-review-progress). The rejection spends no call retry, review or fix round. For failed calls, use the [retry rules](poll-call-failures.md).

- If origin's head lacks the PR's recorded anchor commit, treat the branch as rewritten. Do not merge. Report the PR red "branch rewritten".
  - For example, a teammate rebases and force-pushes. After origin rejects your push, you find that the anchor commit is missing from origin.

## Conflicts the watch resolves

- When the merge from origin conflicts, resolve the conflict in the clone, commit the merge with the trailer and push.
  - Include the merge commit’s SHA in the review described under "Fix rounds" in `SKILL.md`.

  - Review only the changes made to resolve conflicts. Exclude the teammate's incoming changes.

- For a main fix in the lowest watched layer, run `git cherry-pick -n <commit>` with the literal commit ID. Inspect the staged change and commit it with the watch's trailer.
  - This uses none of the receiving layer's fix rounds.

  - Resolve conflicts the same way when carrying a fix up the stack or cherry-picking a main fix.

    Include the resulting commit in the review. Review only the changes that resolved the conflicts.

  - For example, layer 1's fix conflicts in one file in layer 2. Commit the merge on layer 2 without spending a round. Include the merge SHA in the review.

## Conflicts the watch cannot resolve

- If you cannot resolve a conflict, abort the merge or cherry-pick, push nothing for it and report the PR red "conflict unresolved".
  - A half-finished merge in the clone blocks every later fix and push.

  - List the unfinished work in the outcome block.

- If a thread action fails, follow the retry and completion rules in [Review threads](review-threads.md). Leave no merge or cherry-pick in progress after an attempt.

## The test guard

- Never skip, delete or loosen a test, lint rule or CI step in any watch commit, including commits by address-pr-comments.

  - Keep existing test inputs, assertion coverage, and matcher strictness when updating an expected value.

  - Weakening a check can hide the failure the check was meant to detect.

- Automatically correct outdated expected values in assertions or golden fixtures when CI identifies the mismatch and the documented intent of the PR establishes the exact new result for the same inputs.

  - Cite the PR description, linked acceptance criteria or agreed contract that establishes the new value. The actual output alone cannot tell you what the author intended.

  - Change only the affected expected values. Keep unrelated fields and checks intact. Run the usual fresh CI and fix-commit review.

  - If CI returns the documented billing email where a test expects the school email, update the expected address and keep the exact equality assertion.

- If the intended result is ambiguous or the fix would weaken a check, apply the red outcome in [Cases that get no fix](fix-routing.md#cases-that-get-no-fix).

- Check the diff of every watch commit against this guard before pushing it, and drop a commit that breaks it.
