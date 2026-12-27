# Routing a red check to its fix

Before fixing a failed check, use these rules to choose the branch. See "Fix rounds" in `SKILL.md` for the attempt limit.

Every fetch, fix, cherry-pick and push runs in the watch's own clone, as [the polling instructions](../SKILL.md#clones-and-the-developers-working-tree) states.

## Contents

- Finding the owner of a red
- A red the PR's own diff introduced
- A red a lower layer introduced
- A red already on the default branch
- Cases that get no fix
- Propagating a fix
- Layers that depend on a lower layer's fix

## Finding the owner of a red

Charge unrelated build repairs to [fix rounds](../SKILL.md#fix-rounds). Preserve review attempts and outstanding IDs across CI work. A poll, rerun or carry spends no review round. Recheck changed revisions before closure.

- Identify whether the PR's own diff, a lower layer in its stack or the default branch introduced the failure.
  - Fixing the wrong branch leaves the check red.

- Before deciding where to fix a failure, check "Cases that get no fix".

- If an outdated expectation qualifies under the [test guard](push-and-conflicts.md#the-test-guard), fix it in the PR whose intended behavior change broke the test, even if the test came from the base branch.

## A red the PR's own diff introduced

- Push a fix commit to that PR's branch with a plain push, never a force push.
  - For example, if lint fails on a line the PR added, commit the fix to its branch. The next poll checks that commit.

- If the fix attempt errors, fails to build or leaves nothing to commit, push nothing. The attempt still counts as a round under "Fix rounds" in `SKILL.md`.

## A red a lower layer introduced

- Commit the fix where the failure began, then carry it through every higher layer in the stack.
  - A fix in the higher, failing layer could disappear or cause a conflict when the lower layer changes.

  - For example, layer 1 breaks a test in layer 3 of a 3-layer stack. Commit the fix only to layer 1 and propagate it through layers 2 and 3.

- The stack counts as done only once every layer in it is green.

## A red already on the default branch

- Open a fix PR to the default branch and comment a link to it on the watched PR.
  - Then cherry-pick the fix into the watched PR, and add the fix PR to the watched set.
  - Poll the fix PR on the same schedule as the others. Apply "Fix rounds" in `SKILL.md` to it too.

- For a stack, cherry-pick the main fix into the lowest watched layer only. Carry it up to the others from there.
  - In a full 3-layer stack, cherry-pick into layer 1. If the watch covers only layers 2 and 3, cherry-pick into layer 2.

- If the same default-branch failure affects multiple watched PRs, open one fix PR and cherry-pick the fix into each.

- If a fix PR fails because of another existing default-branch failure, open no further fix PR. Report the fix PR red "main red".

## Cases that get no fix

- [Branch verification](../SKILL.md#verify-and-update-the-pr-branch) blocks a PR with an unresolved base conflict regardless of its head checks.

- If a lower layer outside the watched set causes a watched layer to fail, make no fix and commit nothing to any layer.
  - Report it red "lower layer red: <layer> not watched".
  - If the watch covers layers 2 and 3 and layer 1 breaks layer 2, report layer 2 red "lower layer red: layer 1 not watched".

- If the only fix requires a change the test guard forbids, report the PR red "fix needs a test change".

## Propagating a fix

- Carry a watched PR's fix only to PRs that build on it, directly or indirectly.
  - If PR-1 and PR-2 both target the default branch, a fix on PR-1 gives PR-2 no commit.

- Use `next_carry_layer` in `scripts/watch_state.py` to find the next layer that needs an open fix.
  - Record every layer the fix reaches in `carried_layers` so a later watch can resume propagation where this one stopped.

- Carrying a fix into a higher layer uses none of that layer's fix rounds.
  - A layer that used 3 rounds can still use its fourth if it receives a fix from below and then fails on its own code.

## Layers that depend on a lower layer's fix

- If a layer leaves the watched set without merging or settles red, mark every higher layer that depends on its fix as settled red.
  - Do not hold the watch open for those layers.

- Report each such layer red "lower layer red: <layer> <reason>", with the lower layer's own red reason.
  - If layer 1 is red "round cap hit" and causes layer 2 to fail, report layer 2 red "lower layer red: layer 1 round cap hit".

  - If layer 1 left because authentication failed, report dependent layers 2 and 3 red "lower layer red: layer 1 auth failure".

  - If layer 1 closed without merging, report each layer above it that depends on its fix red "lower layer closed: layer 1" instead.

  - The watch then stops with "no PR left to fix" once every other PR is settled.
