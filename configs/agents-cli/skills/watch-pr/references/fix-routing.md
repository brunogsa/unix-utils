# Routing a red check to its fix

Read this before fixing a red check. Use it to choose the branch for the fix. See "Fix rounds" in `SKILL.md` for the attempt limit.

Every fetch, fix, cherry-pick and push runs in the watch's own clone, as `references/polling.md` states.

## Contents

- Finding the owner of a red
- A red the PR's own diff introduced
- A red a lower layer introduced
- A red already on the default branch
- Cases that get no fix
- Propagating a fix
- Layers that depend on a lower layer's fix

## Finding the owner of a red

- Identify whether the PR's own diff, a lower layer in its stack or the default branch introduced the failure.
  - Fixing the wrong branch leaves the check red.

- Check the no-fix cases in "Cases that get no fix" before routing any fix.

- Route a stale expectation that qualifies under the [test guard](push-and-conflicts.md#the-test-guard) to the PR whose intended behavior change caused the failure, even when the test came from its base.

## A red the PR's own diff introduced

- Push a fix commit to that PR's branch with a plain push, never a force push.
  - For example, if lint fails on a line the PR added, commit the fix to its branch. The next poll checks that commit.

- If the fix attempt errors, fails to build or leaves nothing to commit, push nothing. The attempt still counts as a round under "Fix rounds" in `SKILL.md`.

## A red a lower layer introduced

- Commit the fix in the lower layer that introduced the failure, then propagate it up through every layer above it.
  - Why: a fix commit on the failing higher layer would be lost or conflict when the lower layer changes.

  - For example, layer 1 breaks a test in layer 3 of a 3-layer stack. Commit the fix only to layer 1 and propagate it through layers 2 and 3.

- The stack counts as done only once every layer in it is green.

## A red already on the default branch

- Open a fix PR to the default branch and comment a link to it on the watched PR.
  - Then cherry-pick the fix into the watched PR, and add the fix PR to the watched set.
  - The fix PR is watched with the same cadence as every other PR and follows "Fix rounds" in `SKILL.md`.

- When the watched set is a stack, cherry-pick the main fix into the stack's lowest watched layer only, and carry it up by propagation.
  - In a full 3-layer stack, cherry-pick into layer 1. If the watch covers only layers 2 and 3, cherry-pick into layer 2.

- If the same default-branch failure affects multiple watched PRs, open one fix PR and cherry-pick the fix into each.

- If a fix PR fails because of another existing default-branch failure, open no further fix PR. Report the fix PR red "main red".

## Cases that get no fix

- A PR with an unresolved base conflict remains blocked by
  [branch verification](mergeability.md). Its head checks do not decide this
  outcome.

- If a lower layer outside the watched set causes a watched layer to fail, make no fix and commit nothing to any layer.
  - Report it red "lower layer red: <layer> not watched".
  - Example: a watch over layers 2 and 3 where layer 1's change breaks layer 2 reports layer 2 red "lower layer red: layer 1 not watched".

- If the only fix requires a change the test guard forbids, report the PR red "fix needs a test change".

## Propagating a fix

- Propagate a watched PR's fix only to PRs whose base chain includes it.
  - Example: with PR-1 and PR-2 both based on the default branch, a fix on PR-1 gives PR-2 no commit.

- Use `next_carry_layer` in `scripts/watch_state.py` to find the next layer that needs an open fix.
  - Record every layer the fix reaches in `carried_layers` so a later watch can resume propagation where this one stopped.

- A fix that propagates into a higher layer spends none of that layer's fix rounds.
  - Example: a layer with 3 rounds used still gets its next round when a lower layer's fix propagates in and the layer then fails on its own code.

## Layers that depend on a lower layer's fix

- If a layer leaves the watched set without merging or settles red, mark every higher layer that depends on its fix as settled red.
  - Do not hold the watch open for those layers.

- Report each such layer red "lower layer red: <layer> <reason>", with the lower layer's own red reason.
  - Example: layer 1 is red "round cap hit", so layer 2, which fails because of layer 1, is red "lower layer red: layer 1 round cap hit".

  - Example: layer 1 left on an auth failure, so layers 2 and 3 are red "lower layer red: layer 1 auth failure".

  - Example: layer 1 closed unmerged, so report each layer above it that depends on its fix red "lower layer closed: layer 1" instead.

  - The watch then stops with "no PR left to fix" once every other PR is settled.
