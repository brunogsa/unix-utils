---
name: run-tasks-in-worktrees
description: "Run independent items concurrently, one git worktree each, then merge back so history reads sequential. Trigger: an orchestrator has 2+ dispatchable items to fan out - implement's parallel wave, or any fan-out that would share one index."
---

# Parallel execution in per-item worktrees

Give concurrent tasks separate worktrees so each uses its own Git index. To provision an existing checkout, use the standalone operation below.
Dispatch a single item in the main tree. Sequential runs need no new worktrees.

The caller identifies independent items from its dependency data. Never ask the user which items can run in parallel.

## What the caller supplies

Require only these four inputs.

- **The candidate set** contains IDs of items whose dependencies the caller has verified. This skill never reads a dependency graph.

- **One file list per candidate** names the paths that item expects to touch. Both checks below use these lists.
- **A base commit** supplies the SHA for every worktree. Resolve HEAD once for the whole set so every sibling starts from the same revision.
- **A slug** uniquely identifies the run in branch names and worktree paths so concurrent runs cannot collide.

This skill handles the remaining checks and operations.
Each extra input would add another requirement for every new caller.

## Eligibility - two file predicates the caller has not checked

Dependencies determine execution order. Two independent items can still edit the same file and conflict during the merge.

Run both checks on the candidate set.

- **Check for shared files between candidates** by comparing each pair of file lists.

- **Exclude items that touch uncommitted paths in the main tree.** Find those paths with `git status --porcelain`.
  A fast-forward merge would stop to avoid overwriting local changes.

When candidates overlap, keep the lowest ID. Reconsider the others in a later round after the conflicting item merges.

Cap the set at 4. More worktrees compete for disk access and test runners. The merge queue grows with little reduction in elapsed time.

If fewer than 2 items remain, return them to the caller for dispatch in the main tree. Create no worktrees.

## Naming and creating each worktree

Create one sibling checkout per item at `<repo>/../<repo>-<worktree-slug>`.

Use `<slug>-t<id>` as the worktree slug and the checkout directory's basename as the repo name.

The repo prefix and item id avoid collisions, and a sibling directory survives reboots that clear temporary storage.

```bash
git worktree add -b "parallel/<slug>/t<id>" "<repo-root>/../<repo>-<slug>-t<id>" "<base-sha>"
```

Use the captured base commit even if `HEAD` moves. All worktrees need the same base for a predictable merge order.

Each worktree starts clean at that commit. Its diff contains only that item's edits, so uncommitted changes in the main tree require no hunk staging.

### Provision an existing checkout

Accept the original checkout, the existing destination worktree and the relative paths of required untracked inputs.
Parallel tasks may also need local dependency directories. A per-unit caller supplies its plan and optional spec. Return the destination path and any missing inputs.

For each required untracked input, create a symlink at the same relative path in the destination. Use the absolute source path.
Both worktrees then see edits to a plan, spec or shared note. Use the checked-out commit for tracked inputs already present.

Copy checkout `.env*` files, including nested project environments, as independent files at the same relative paths.
On retry, preserve existing destination files and links. Report conflicting destinations before dispatch.

For parallel tasks, inspect `git ls-files --others --ignored --exclude-standard --directory` in the source checkout.
Link the ignored dependency directories that tests or hooks require, including nested `node_modules`. Strip trailing slashes before linking.
If a task changes a dependency manifest or lockfile, unlink the dependency directory and install a private copy before modifying it.

The caller retains ownership of creation, dispatch, merge and cleanup. Provisioning an existing worktree performs none of those operations.

## The write that prevents a double dispatch

Before spawning any agents, mark each item in flight in the ledger the caller checks for eligibility. Record its branch and worktree path there.

Only the in-flight mark prevents a later round from assigning the same item to a second worktree.

If the caller has no ledger, dispatch the wave once and skip top-up rounds.

## Dispatch - one message for the whole set

Spawn every agent in the set in a single message, so they run concurrently.
Separate messages would serialize dispatch and waste the time saved by parallel work.

Add the required worktree path and branch name to each item's usual prompt.

## Asking for a top-up while the wave runs

When checking eligibility during a wave, account for items already in flight.
Otherwise the query may mistake active work for a stalled run and wait for human intervention.

Run both file checks on every new candidate. Include files used by **active** siblings as well as finished ones.

## Merge-back - rebase in the worktree, fast-forward in the main tree

After every item reports a terminal outcome, merge only the items the caller accepted, one at a time in ascending ID order, unless the caller’s chain-abort rule halts the wave.

Ascending ID order keeps the commits in the same linear order as a sequential run.

```bash
git -C "<worktree-path>" rebase "<base-branch>"
git -C "<repo-root>" merge --ff-only "parallel/<slug>/t<id>"
```

Rebase inside the worktree because Git refuses to rebase a branch checked out elsewhere.

Rebase every branch, including the first. The first rebase does nothing, but using the same two commands avoids a special case.

A rebase conflict means the file-disjointness predicate was wrong for that pair.
Run `git rebase --abort`. Preserve the worktree and branch, then follow the caller's halt procedure and name the branch.
This lets a human inspect the conflicting changes before resolving them.

## Cleanup, and the exception it carves

After each merge, inspect the worktree root for `proofs/` or manual proof files returned by [proof-standards](../proof-standards/SKILL.md).
Until 2027-03-18, also treat the legacy `evidences/` folder and `evidence_*.md` files as proof.
If you find any proof, retain the worktree and branch. Report both for human cleanup after proof handoff.

Otherwise, run `git worktree remove "<worktree-path>"`. If it succeeds, run
`git branch -d "parallel/<slug>/t<id>"` in a separate call.

`git branch -d` refuses an unmerged branch, so the delete cannot outrun the merge.

If removal fails, retain the worktree and branch and report both with Git's error for the user's batch cleanup. Never use `--force`, because it can erase local files.

On a halt or rebase conflict, stop all cleanup. Branches may hold unmerged work. Keep every worktree and name each one in the halt message.

Leave caller-created worktrees alone. They may hold material the user still needs to review.

## What parallelism does not change

- The orchestrator stays the only role that creates a branch or a worktree, and the only role that spawns agents. A dispatched agent never checks anything out.

- Run the caller's acceptance check for each report as it arrives. Retry a failed item in its own worktree while the others continue.

- A failure or block inside a set is that item's alone. Its siblings finish and merge normally, and the caller's retry and chain-abort rules apply exactly as in a sequential run.

An agent may see little or no history in `git log <base-sha>..HEAD` because other agents commit to their own branches.

Explain this in the dispatch prompt so the agent doesn't investigate missing commits. Agent files omit this detail.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow to human readers. Don't load it. Follow the steps above and regenerate the diagram when the workflow changes.
