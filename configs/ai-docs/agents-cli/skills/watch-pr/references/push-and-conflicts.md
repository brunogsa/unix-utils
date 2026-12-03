# Pushing watch commits, merge conflicts and the test guard

Read this before the watch's first commit, push or merge, and at each poll start for the abort check below.

The watch's clone, and the rule never to touch the developer's working tree, are in `references/polling.md`; every step here runs in that clone.

## Contents

- Marking the watch's commits
- Pushing and a rejected push
- Conflicts the watch resolves
- Conflicts the watch cannot resolve
- Merges left in progress
- The test guard

## Marking the watch's commits

- Include the trailer line `Generated-By: watch-pr` in every commit the watch writes.
  - This covers fix commits, conflict-merge commits, cherry-picks and every commit an address-pr-comments run inside the watch makes.

  - Why: the trailer lets a later count of fix escapes attribute a commit to the watch and never to the developer.

- Pass the trailer to `address-pr-comments` so its workers write it when committing.
  Check that trailer before publication. Keep the verified commit hashes used
  in the review and reply drafts.
  - That commit keeps address-pr-comments' own marker as well, so it is identifiable as both.

  - Never amend a commit already pushed.

- Never put the trailer on a commit the developer or a teammate wrote, such as one merged in from origin.

## Pushing and a rejected push

- Push from the watch's clone using the
  [fast-forward push form](../../commit-standards/SKILL.md).

- When origin rejects the push because the branch moved on origin, fetch, merge origin's branch into the clone's branch and push again.
  - Why: a force push or a rebase would erase the commit a teammate pushed after the watch's last fetch.

  - Example: a teammate pushes after the watch's last fetch; the fix push is rejected, the watch merges origin's branch, pushes without force, and origin keeps the teammate's commit.

- A rejection is not a call failure and spends no round; `references/polling.md` lists the failures that are.

- When origin's head lacks the commit the watch recorded for that PR as its anchor, the branch was rewritten: make no merge, and report the PR red "branch rewritten".
  - Example: a teammate rebases and force-pushes, so the rejected push finds the watch's anchor gone from origin.

- A teammate's force push while the watch has no local commit pending is not a rewrite: move the anchor to origin's new head at the next poll.

## Conflicts the watch resolves

- When the merge from origin conflicts, resolve the conflict in the clone, commit the merge with the trailer and push.
  - The fix-commit review of "Fix rounds" in `SKILL.md` lists that merge commit's SHA.

  - That review covers only the conflict-resolution hunks, never the teammate's merged-in change.

- For a main fix in the lowest watched layer, run `git cherry-pick -n <commit>` with the literal commit ID.
  Inspect the staged change and commit it with the watch's trailer.
  - The layer receiving it spends no round.

  - If carrying a fix up the stack or cherry-picking a main fix conflicts, resolve it the same way.
    Include the resulting commit in the fix-commit review, covering only its conflict hunks.

  - Example: layer 1's fix conflicts in one file when merged into layer 2; the merge lands on layer 2, layer 2 spends no round, and the review lists the merge SHA.

## Conflicts the watch cannot resolve

- A conflict the watch cannot resolve: abort the merge or cherry-pick, push nothing for it and report the PR red "conflict unresolved".
  - Why: a half-finished merge in the clone blocks every later fix and push.

  - List in the outcome block what it could not finish.

- For thread action failures, apply the retry and completion rules in
  [Review threads](review-threads.md). Leave no merge or cherry-pick in
  progress after an attempt.

## Merges left in progress

- At the start of every poll, abort any merge or cherry-pick left in progress in each of the watch's clones, with `git merge --abort` or `git cherry-pick --abort`.
  - Why: a turn end, a compaction or a crash can strand one mid-resolution, and the next poll must start from a clean clone.

## The test guard

- No commit the watch writes, an address-pr-comments commit inside the watch included, may skip, delete or loosen a test, a lint rule or a CI step.
  - Add no skip, delete no test, relax no lint rule and remove no CI step.

  - Keep existing test inputs, assertion coverage, and matcher strictness when updating an expected value.

  - Why: a green check reached by weakening the check proves nothing.

- Automatically correct stale expected values in assertions or golden fixtures when CI identifies the mismatch and documented PR intent establishes the exact new result for the same inputs.

  - Cite the PR description, linked acceptance criteria, or agreed contract that establishes the new value. Actual output alone establishes no intent.

  - Change only the affected expected values. Keep unrelated fields and checks intact. Run the usual fresh CI and fix-commit review.

  - Example: if CI returns the documented billing email where a test expects the school email, update the expected address and keep the exact equality assertion.

- If the intended result is ambiguous or the fix would weaken a check, apply the red outcome in [Cases that get no fix](fix-routing.md#cases-that-get-no-fix).

- Check the diff of every watch commit against this guard before pushing it, and drop a commit that breaks it.
