# Routing a red check to its fix

Read this when a poll finds a red check, before any fix. It says where the fix lands; "Fix rounds" in `SKILL.md` says how many tries it gets.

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

- Decide first which of three places owns the failure: the PR's own diff, a lower layer of its stack, or the default branch.
  - Why: the owner decides where the fix commit lands, and a fix on the wrong branch leaves the check red.

- Check the no-fix cases in "Cases that get no fix" before routing any fix.

- Route a stale expectation that qualifies under the [test guard](push-and-conflicts.md#the-test-guard) to the PR whose intended behavior change caused the failure, even when the test came from its base.

## A red the PR's own diff introduced

- Push a fix commit to that PR's branch with a plain push, never a force push.
  - Example: a lint check fails on a line the PR's diff added, so a new commit lands on the PR's branch and the next poll re-reads its checks.

- A fix attempt that errors, does not build or leaves nothing to commit pushes nothing, and still spends a round; see "Fix rounds" in `SKILL.md`.

## A red a lower layer introduced

- Commit the fix in the lower layer that introduced the failure, then propagate it up through every layer above it.
  - Why: a fix commit on the failing higher layer would be lost or conflict when the lower layer changes.

  - Example: layer 1's change breaks layer 3's test in a 3-layer stack.

  - The fix commit lands on layer 1, layers 2 and 3 each receive it, and none lands directly on layer 2 or 3.

- The stack counts as done only once every layer in it is green.

## A red already on the default branch

- Open a fix PR to the default branch and comment a link to it on the watched PR.
  - Then cherry-pick the fix into the watched PR, and add the fix PR to the watched set.
  - The fix PR is watched with the same cadence as every other PR and follows "Fix rounds" in `SKILL.md`.

- When the watched set is a stack, cherry-pick the main fix into the stack's lowest watched layer only, and carry it up by propagation.
  - Example: over a full 3-layer stack the cherry-pick lands on layer 1; over layers 2 and 3 only, it lands on layer 2, the lowest watched layer.

- When two or more watched PRs fail on the same red on the default branch, open exactly one fix PR and cherry-pick it into each.

- When a fix PR to the default branch is red on another red already on the default branch, open no further fix PR and report it red "main red".

## Cases that get no fix

- A PR with an unresolved base conflict remains blocked by
  [branch verification](mergeability.md). Its head checks do not decide this
  outcome.

- A watched layer whose failure is caused by a lower layer outside the watched set: make no fix and commit nothing to any layer.
  - Report it red "lower layer red: <layer> not watched".
  - Example: a watch over layers 2 and 3 where layer 1's change breaks layer 2 reports layer 2 red "lower layer red: layer 1 not watched".

- If the only fix requires a change the test guard forbids, report the PR red "fix needs a test change".

## Propagating a fix

- Propagate a fix landed on a watched PR only into PRs whose base chain contains the fixed PR.
  - Example: with PR-1 and PR-2 both based on the default branch, a fix on PR-1 gives PR-2 no commit.

- Find the next layer to carry an open fix to with `next_carry_layer` in `scripts/watch_state.py`.
  - Record each layer the fix reached in the state's `carried_layers`, so a later watch resumes the carry where this one stopped.

- A fix that propagates into a higher layer spends none of that layer's fix rounds.
  - Example: a layer with 3 rounds used still gets its next round when a lower layer's fix propagates in and the layer then fails on its own code.

## Layers that depend on a lower layer's fix

- When a layer leaves the watched set other than by merge, or settles red, settle red every layer above it that depends on its fix.
  - Do not hold the watch open for those layers.

- Report each such layer red "lower layer red: <layer> <reason>", with the lower layer's own red reason.
  - Example: layer 1 is red "round cap hit", so layer 2, which fails because of layer 1, is red "lower layer red: layer 1 round cap hit".

  - Example: layer 1 left on an auth failure, so layers 2 and 3 are red "lower layer red: layer 1 auth failure".

  - Example: layer 1 closed unmerged, so report each layer above it that depends on its fix red "lower layer closed: layer 1" instead.

  - The watch then stops with "no PR left to fix" once every other PR is settled.
