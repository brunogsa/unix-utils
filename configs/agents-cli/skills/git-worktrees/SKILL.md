---
name: git-worktrees
description: "Run independent items concurrently, one git worktree each, then merge back so history reads sequential. Trigger: an orchestrator has 2+ dispatchable items to fan out - implement's parallel wave, or any fan-out that would share one index."
---

# Parallel execution in per-item worktrees

Give concurrent tasks separate worktrees so each can stage changes in its own Git index. To prepare an existing checkout, use the standalone operation below.

Dispatch a single item in the main tree. Sequential runs need no new worktrees.

The caller checks dependencies to identify independent items. Never ask the user which items can run in parallel.

## What the caller supplies

Require only these four inputs.

- **The candidate set** lists the IDs of items whose dependencies the caller has verified. This skill never reads a dependency graph.

- **One file list per candidate** names the paths that item expects to touch. Both checks below use these lists.
- **A base commit** gives every worktree the same starting point. Look up the SHA of HEAD once and use it for all worktrees in the set.

- **A slug** is a short name unique to this run. Include it in branch names and worktree paths so concurrent runs cannot use the same names.

This skill handles the remaining checks and operations.

Each extra input would add another requirement for every new caller.

## Eligibility - two file predicates the caller has not checked

Dependencies determine execution order. Two independent items can still edit the same file and conflict during the merge.

Run both checks on the candidate set.

- **Check for shared files between candidates** by comparing each pair of file lists.

- **Exclude items that touch uncommitted paths in the main tree.** Find those paths with `git status --porcelain`.

  A fast-forward merge would stop to avoid overwriting local changes.

When items share a file, keep the one with the lowest ID. Reconsider the others in a later round after that item merges.

Run at most 4 items together. More worktrees compete for disk access and test runners. The queue of branches to merge grows while saving little time.

If fewer than 2 items remain, return them to the caller to run in the main tree. Create no worktrees.

## Naming and creating each worktree

Create one sibling checkout per item at `<repo>/../<repo>-<worktree-slug>`.

Use `<slug>-t<id>` as the worktree slug. For the repo name, use the last part of the checkout directory's path.

The repo name and item ID keep worktree names distinct. A directory beside the repo survives reboots that clear temporary storage.

```bash
git worktree add -b "parallel/<slug>/t<id>" "<repo-root>/../<repo>-<slug>-t<id>" "<base-sha>"
```

Use the captured base commit even if `HEAD` moves. All worktrees need the same base for a predictable merge order.

Each worktree starts clean at that commit. Its diff contains only that item's edits, so you can stage changes without separating them from uncommitted edits in the main tree.

### Provision an existing checkout

The caller supplies the original checkout, the existing destination worktree and the relative paths of required untracked files or directories.

Parallel tasks may also need local dependency directories. When preparing one unit at a time, the caller supplies its plan and optional spec. Return the destination path and any missing inputs.

For each required untracked input, create a symlink at the same relative path in the destination. Use the absolute source path.

Both worktrees then see edits to a plan, spec or shared note. Use the checked-out commit for tracked inputs already present.

Copy `.env*` files from the checkout, including those in nested projects. Keep the same relative paths and give each worktree its own copies.

On retry, preserve existing destination files and links. Report conflicting destinations before dispatch.

For parallel tasks, inspect `git ls-files --others --ignored --exclude-standard --directory` in the source checkout.

Link the ignored dependency directories that tests or hooks require, including nested `node_modules`. Strip trailing slashes before linking.

If a task changes a dependency manifest or lockfile, unlink the dependency directory and install a private copy before modifying it.

The caller still creates worktrees, assigns tasks, merges branches and cleans up. Preparing an existing worktree does none of these things.

## The write that prevents a double dispatch

Before starting any agents, mark each item as in flight in the record the caller checks for eligible work. Record its branch and worktree path there.

Only this mark stops a later round from assigning the same item to a second worktree.

If the caller keeps no such record, start the group of tasks once. Do not add more tasks while they run.

## Dispatch isolated work

Have [swarm](../swarm/SKILL.md) coordinate eligible assignments. Before adding tasks, reserve child slots as described in the Session budget section of [dispatch-and-verify-agent](../dispatch-and-verify-agent/SKILL.md). The caller accepts and integrates the results.

Add the required worktree path and branch name to each item's usual prompt.

## Asking for a top-up while the wave runs

When looking for more work during a run, account for tasks already in progress.

Otherwise the check may mistake active work for a stalled run and wait for human intervention.

Run both file checks on every new candidate. Check against files used by **active** tasks as well as finished ones in this group.

## Merge-back - rebase in the worktree, fast-forward in the main tree

Wait for a final result from every item. Unless the caller's chain-abort rule stops the run, merge only accepted items, one at a time, starting with the lowest ID.

Ascending ID order keeps the commits in the same linear order as a sequential run.

```bash
git -C "<worktree-path>" rebase "<base-branch>"
git -C "<repo-root>" merge --ff-only "parallel/<slug>/t<id>"
```

Rebase inside the worktree because Git refuses to rebase a branch checked out elsewhere.

Rebase every branch, including the first. The first rebase does nothing, but using the same two commands avoids a special case.

A rebase conflict means the check for overlapping files missed a conflict between those items.

Run `git rebase --abort`. Preserve the worktree and branch, then follow the caller's halt procedure and name the branch.

This lets a human inspect the conflicting changes before resolving them.

## Cleanup, and the exception it carves

After each merge, inspect the worktree root for `proofs/` or manual proof files returned by [proof-standards](../proof-standards/SKILL.md).

Until 2027-03-18, also treat the legacy `evidences/` folder and `evidence_*.md` files as proof.

If you find any proof, keep the worktree and branch. Report both so the user can clean them up after receiving the proof.

Otherwise, run `git worktree remove "<worktree-path>"`. If it succeeds, run `git branch -d "parallel/<slug>/t<id>"` in a separate call.

`git branch -d` refuses to delete a branch that has not merged.

If removal fails, retain the worktree and branch and report both with Git's error for the user's batch cleanup. Never use `--force`, because it can erase local files.

On a halt or rebase conflict, stop all cleanup. Branches may hold unmerged work. Keep every worktree and name each one in the halt message.

Leave caller-created worktrees alone. They may hold material the user still needs to review.

## What parallelism does not change

- The root creates branches and worktrees. Each owner passes its assigned checkout to every child. Only the root switches branches.

- Run the caller's acceptance check for each report as it arrives. Retry a failed item in its own worktree while the others continue.

- A failure or block affects only that item. Other items finish and merge normally. Apply the caller's retry and chain-abort rules as in a sequential run.

An agent may see little or no history in `git log <base-sha>..HEAD` because other agents commit to their own branches.

Explain this in the prompt so the agent doesn’t investigate missing commits. Agent files omit this detail.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow to human readers. Don't load it. Follow the steps above and regenerate the diagram when the workflow changes.
