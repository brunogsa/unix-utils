---
name: git-worktrees
description: "Use when a task, PR or check needs an isolated Git index. Reserve capacity, create and inspect disposable worktrees, then remove verified ones. Return paths and holds. For an existing checkout, provision only requested inputs."
---

# Manage isolated Git worktrees

Give each assigned item its own checkout and index, even when only one item is ready. For a caller-owned checkout, use only [Provision an existing checkout](#provision-an-existing-checkout).

For plans, [implement](../implement/SKILL.md) owns scheduling, readiness, acceptance, integration and publication. [Swarm](../swarm/SKILL.md) coordinates workers and confirms when they and their subprocesses have stopped. Only the coordinator manages the assigned branches and worktrees.

On pause, preserve all checkouts, reservations and refs. Wait for authorized [recovery](#recover-the-same-run). Never fall back to the main checkout, change another session's index or delete anything to make room.

## Provision an existing checkout

Use this operation only when the caller supplies the original root, an existing destination and required relative paths, such as a plan and optional spec. Verify both roots and the destination's Git registration. Never adopt, reserve, dispatch, merge or clean up the caller's checkout.

Use tracked inputs from the selected commit. For each required untracked input or ignored dependency, verify its source outside `.worktrees/`. Link the absolute source at the same relative path. Reject traversal, symlink redirects and conflicting targets. Preserve existing files and links on retry.

Omit secrets by default. Copy an explicitly authorized `.env*` file privately at the same relative path. Never search sibling checkouts for inputs. Return the destination path, missing inputs and conflicts. Hold dispatch until the caller resolves them.

## What the caller supplies

For each disposable checkout, require a unique run ID, item ID, full verified base commit, checkout kind and peak number of simultaneous extra checkouts. Start each ID with an ASCII letter or digit. Use only ASCII letters, digits, dots, underscores and hyphens.

Use [worktree-lifecycle.py](scripts/worktree-lifecycle.py) from a checkout of the target repository. Run `python3 <script> <action> --run <run> --item <item>`. Add `--slot <slot>` for every action except `reserve`. Read the JSON status and exit code. Hold on refusal, missing evidence or an unexpected result.

## Reserve capacity

Run `reserve` with `--helpers <count>`, including zero. [Worktree capacity](../../scripts/worktree_capacity.py) locks the shared Git directory and reserves the whole request atomically across sessions. The 64 slots per repository count pending, active and retained checkouts once each, including detached helpers. Caller-owned checkouts do not count. A reservation grants no worker capacity.

For a new PR, use the first task’s `--item` and add `--integration <pr-item>`. This reserves the PR, first task and helpers in one operation. Use the separate `integration` slot for the PR and `slots` for the task and helpers.

- On `queued`, return the whole request to the caller's queue, even on exit 0. Create nothing. Have the caller recheck readiness when capacity changes.
- On `reserved`, save the ordered `slots` with the owner. The first belongs to the item. Give each concurrent helper a different remaining slot.

## Naming and creating each worktree

Run `create` with `--base <full-commit>` and the options for that item. Record the destination now so cleanup can verify the accepted commit independently.

| Item | Options |
| --- | --- |
| Temporary task branch | `--kind task --branch <new-branch> --destination <local-integration-branch>` |
| Pull request | `--kind pr --branch <new-branch> --destination <remote>/<new-branch>` |
| Detached check | `--detach` |

For a fresh checkout of an existing PR branch, use `--existing-pr --destination origin/<branch>`. Require an unoccupied branch and use its exact local tip as the base.

Fetch from `origin` before each attempt. Verify that the local tip equals or precedes the refreshed `origin/<branch>` tracking ref and that the ref matches the live remote tip. Never adopt a checkout or retarget an unrelated branch.

Even from a linked checkout, the helper uses `<primary-checkout>/.worktrees/<run>-<item>/`. Extra slots append `-<slot>` to the directory name. Reject collisions, symlinked paths and nested worktrees. The helper preserves other local `info/exclude` rules and verifies `/.worktrees/` before creation.

Repeat `--require <name>` only for required, ignored, nonhidden directories directly under the primary root. Treat links as read-only. If dependencies will change, install a private copy instead. Never import sibling dependencies or secrets. Limit tests, scans and indexing to the selected checkout.

Route caches and temporary outputs outside the checkout. For a known reproducible output, pass `--expected-output` with a JSON object containing `run`, relative `path` and lowercase hexadecimal `sha256`. Repeat for each file. Never approve an unexpected file by hashing it after the fact.

The helper records intent and verified results in the shared Git directory. Before work starts, use `inspect` to check the disposable owner, path, filesystem identity, Git registration, branch, initial commit and links. It expects HEAD at the base.

After verified progress, pass `--expected-tip <full-sha>` to inspect that exact descendant. Never derive the expected tip from the checkout being checked. Return the verified `ready` path and branch for the caller to record before dispatch.

## Delegate detached checks

For [reserved checkout](../../lib/checkout/reserved_checkout.py) checks, set `HARNESS_WORKTREE_RUN`, `HARNESS_WORKTREE_ITEM` and `HARNESS_WORKTREE_SLOT` together for that helper process only. Pass the item's owner and one extra slot. Standalone checks omit all three and reserve independently.

The helper verifies vacancy, creates a detached checkout and returns it after use. Reuse a delegated slot only after `vacant` confirms removal while retaining the reservation. Once checks finish, run `reconcile` without `--reuse` for each vacant or unused helper slot before releasing the item.

## Clean up each eligible checkout

After acceptance and required integration or publication, clean up each eligible checkout independently. Require confirmed stops for every writer in that checkout. Keep exclusive control through removal. Pass `cleanup` the full `--accepted-tip <commit>`, `--stopped` and the original receipts as repeated `--output` arguments.

- For a task, the recorded integration branch must contain the exact accepted commit.
- For a PR, the retained local branch and the live published remote branch must both point to that commit. Never delete a PR branch.
- A detached check must still point to its reserved commit.

Immediately before removal, recheck ownership, identity, registration, branch, tips, Git operations and inactivity. The [inventory check](../../lib/checkout/checkout_inventory.py) inspects staged, unstaged, untracked and ignored contents without following links. A clean Git status alone cannot authorize removal. Compare raw tracked bytes, symlink targets and executable modes with the index, even if a Git filter reports no change.

Block changes and preserve unknown files, local data, `.env*`, [proof](../proof-standards/SKILL.md), legacy evidence and unexpected runtime outputs. Allow only verified, unchanged dependency links created for this run and reproducible outputs matching the recorded receipts.

Let the helper use unforced `git worktree remove` and verify absence on disk and in Git. Only then may it recheck integration and delete the unchanged temporary task branch with `git branch -d`. Report `released` to the caller. Never force deletion, run `git clean`, remove recursively or sweep other runs.

## Recover the same run

On conflict, interruption, failed cleanup or uncertainty, preserve remaining files, refs and reservations. Report path, branch, reason and pending step. Never infer ownership from age. On authorized resume, check workers, filesystem, registrations and refs against the same run, item and slot. Skip verified completions.

- For interrupted creation, use `reconcile` to verify a checkout at its base or release a confirmed empty slot.
  - Use `--reuse` only to retain a verified vacant slot. A moved checkout still occupies its slot.

- For interrupted cleanup, repeat `cleanup` with the original arguments after rechecking acceptance and inactivity. The helper resumes the recorded step under the shared lock.
  - If a branch exists after an interrupted deletion, keep it. Someone may have recreated the branch at the same commit.

- Keep uncertain slots counted. Return changed capacity to the caller for a readiness check.

## Flowchart (human-facing)

The [flowchart](assets/flowchart.md) is for human readers. Never load it during execution. When changing the workflow, update the diagram and check the [lifecycle tests](scripts/tests/).
