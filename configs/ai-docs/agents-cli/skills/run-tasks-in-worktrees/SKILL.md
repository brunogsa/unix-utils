---
name: run-tasks-in-worktrees
description: "Run independent items concurrently, one git worktree each, then merge back so history reads sequential. Trigger: an orchestrator has 2+ dispatchable items to fan out - implement's parallel wave, or any fan-out that would share one index."
---

# Parallel execution in per-item worktrees

For a parallel batch, create worktrees only to keep concurrent siblings off one index. For an existing checkout, accept the standalone provisioning operation below.
A single-item set dispatches in the main tree as usual, and a sequential run creates none at all.

Parallelism is derived, never asked: the caller's own dependency data already says which items are independent, so a run gets it for free and no interview grows a question for it.

## What the caller supplies

Four inputs, and nothing else:

- **The candidate set** - the ids of items whose dependencies are already satisfied. Computing that is the caller's job; this skill never reads a dependency graph.

- **One file list per candidate** - the paths that item is expected to touch. The two predicates below intersect these.
- **A base commit** - the SHA every worktree branches from, captured once for the whole set, never per item.
- **A slug** - any string unique to the run. It names the branches and the worktree paths, so two concurrent runs never collide.

Everything below is this skill's own, not the caller's to pass in.
Each extra input would be one more precondition a new caller has to satisfy before it can reuse any of this.

## Eligibility - two file predicates the caller has not checked

Dependency satisfaction encodes *ordering*, not *shared files*, so two items with no declared dependency between them can still edit one file and conflict on merge-back.

Both predicates run here, over the candidate set:

- **File-disjoint from each other** - intersect the candidates' file lists pairwise.

- **File-disjoint from the main tree's uncommitted paths** - `git status --porcelain` names them.
A fast-forward merge refuses to overwrite a locally-modified file, so an item touching one would halt the merge-back it was supposed to make cheap.

On any overlap, keep the lowest id and leave the rest for a later round; they become eligible again once the conflicting item lands.

Cap the set at 4. Beyond that the worktrees contend for the same disk and test runners, and the wall-clock curve flattens while the merge-back queue grows.

A set that falls below 2 after all this is not a wave: hand it back to the caller to dispatch in the main tree, and create no worktree at all.

## Naming and creating each worktree

Create one sibling checkout per item at `<repo>/../<repo>-<worktree-slug>`.

Use `<slug>-t<id>` as the worktree slug and the checkout directory's basename as the repo name.

The repo prefix and item id avoid collisions, and a sibling directory survives reboots that clear temporary storage.

```bash
git worktree add -b "parallel/<slug>/t<id>" "<repo-root>/../<repo>-<slug>-t<id>" "<base-sha>"
```

Branching from the base commit rather than `HEAD` keeps every sibling on one common base, which is what makes the merge-back order below deterministic.

A worktree checks out that commit clean, so each item's diff is its own - no hunk staging, whatever the main tree has uncommitted.

### Provision an existing checkout

Accept the original checkout, the already-created destination worktree and the relative paths of required untracked inputs. A parallel task may also need local dependency directories. A per-unit caller supplies its plan and optional spec. Return the destination path and any missing inputs.

For each required untracked input, create a symlink at the same relative path in the destination, using the absolute source path. Both worktrees then see edits to a plan, spec or shared note. A tracked input already present comes from the checked-out commit.

Copy checkout `.env*` files, including nested project environments, as independent files at the same relative paths. On retry preserve existing destination files and links. Report conflicting destinations before dispatch.

For parallel tasks, inspect `git ls-files --others --ignored --exclude-standard --directory` in the source checkout. Link the ignored dependency directories required by tests or hooks, including nested `node_modules`. Strip trailing slashes before linking. A task that changes a dependency manifest or lockfile must unlink that dependency directory and install its own copy before modifying it.

The caller retains ownership of creation, dispatch, merge and cleanup. Provisioning an existing worktree performs none of those operations.

## The write that prevents a double dispatch

Before spawning anything, mark each item in-flight in whatever ledger the caller's eligibility computation reads, recording its branch and worktree path alongside.

Write it *before* the spawn, never after. That in-flight mark is the only thing stopping a later round from dispatching the same item into a second worktree.

A caller with no such ledger has no guard to write: it dispatches its wave once and runs no top-up round.

## Dispatch - one message for the whole set

Spawn every agent in the set in a single message, so they run concurrently.
One message per agent serializes the fan-out and gives back the wall-clock the worktrees just bought.

Each prompt carries two things beyond whatever the caller already pushes per item: the worktree path the agent must work in, and its branch name.

## Asking for a top-up while the wave runs

A caller re-querying its eligibility computation mid-wave must use a query that accounts for in-flight items.
One that assumes nothing is in flight reads a wave-in-progress as a stalled run and stops to wait for a human.

Anything such a query returns must clear both file predicates against the **live** siblings' files too, not just the finished ones.

## Merge-back - rebase in the worktree, fast-forward in the main tree

After every item reports a terminal outcome, merge only the items the caller accepted, one at a time in ascending ID order, unless the caller’s chain-abort rule halts the wave.

Ascending id makes the resulting history identical to a sequential run's - the same commits, in the same order, on one line.

```bash
git -C "<worktree-path>" rebase "<base-branch>"
git -C "<repo-root>" merge --ff-only "parallel/<slug>/t<id>"
```

The rebase runs inside the worktree: git refuses to rebase a branch checked out elsewhere.

Rebase every branch, including the first, where it is a no-op - a uniform two-step has no special case to get wrong.

A rebase conflict means the file-disjointness predicate was wrong for that pair.
Run `git rebase --abort` and leave that worktree and branch untouched, then halt down the caller's own halt path, naming the branch.
Preserving the work is what lets a human resolve it, where guessing at the conflict would bury what actually collided.

## Cleanup, and the exception it carves

After each merge, inspect the worktree root for `proofs/` or manual proof files returned by [proof-standards](../proof-standards/SKILL.md). Until 2027-03-18, also treat the legacy `evidences/` folder and `evidence_*.md` files as proof. When either exists, retain the worktree and branch and report both for human cleanup after proof handoff.

Otherwise, run `git worktree remove "<worktree-path>"`. If it succeeds, run
`git branch -d "parallel/<slug>/t<id>"` in a separate call.

`git branch -d` refuses an unmerged branch, so the delete cannot outrun the merge.

If removal fails, retain the worktree and branch and report both with Git's error for the user's batch cleanup. Never use `--force`, because it can erase local files.

Cleanup stops entirely on the way out of a halt or a rebase conflict - those branches hold unmerged work, so every worktree stays and the halt message names each one.

Leave caller-created worktrees alone. They may hold material the user still needs to review.

## What parallelism does not change

- The orchestrator stays the only role that creates a branch or a worktree, and the only role that spawns agents. A dispatched agent never checks anything out.

- The caller's acceptance check stays per report. Run it as each report lands, so a failure re-dispatches - into its own worktree - while its siblings still work.

- A failure or block inside a set is that item's alone. Its siblings finish and merge normally, and the caller's retry and chain-abort rules apply exactly as in a sequential run.

One thing does change meaning: an agent reading `git log <base-sha>..HEAD` for prior context finds it short or empty, since a sibling's commits sit on that sibling's own branch.

Tell the agent so up front in its dispatch prompt, or it chases the gap as a defect - no agent file says it for you.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
