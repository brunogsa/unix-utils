# Stacked-by-task delivery - one PR per task

Read this only when the developer explicitly requests stacked delivery. It defines the two gates that can override the request, PR order and changes to branch handling.

Once the stack exists, follow [`stacked-prs.md`](stacked-prs.md) for propagation, bottom-up merges, retargeting and native mode.

## The two delivery shapes

Both modes use the same Task Breakdown and PR Breakdown. Only the §1.2 choice determines delivery.

| | What one PR is | What one task is |
|---|---|---|
| **Stacked** | one **task** | a PR in the stack |
| **Not stacked** | one **unit** - a `PR-N` entry, or the whole `<task-ids>` run | one or more commits inside that PR |

In stacked delivery, each unit forms one stack.

A plan whose PR Breakdown reads `Single PR.` with four tasks delivers **one** stack of four PRs.

A plan with `PR-1` and `PR-2` creates **two** separately registered stacks. Describe the `PR-1 → PR-2` dependency in the first PR body for `PR-2`.

## §1.2's stacked choice, and the two gates that can overrule it

§1.2 defaults to non-stacked delivery without asking. Only an explicit request such as "stack it" or "one PR per task" enables stacking.

Stacking forces sequential execution for the entire unit. The developer must choose that trade-off. See "Stacked mode is strictly sequential" below.

Run both gates immediately after the §1.2 request, **before** composing the follow-up ask-me call. Ask about PR order only after an explicit request passes both gates.

If either gate rejects stacking, report which one and proceed with ordinary delivery.

- **`gh stack` is unavailable** when `gh stack --help` exits non-zero. The run can build a stack without it but cannot register one.
- **A selected task depends on two or more selected tasks**. Check for this join with the resolver.

  ```bash
  ~/.claude/skills/implement/scripts/resolve-task-order.py <plan-file> <task-ids>
  ```

  Exit 1 names every offending task and its parents. Report the diagnostic verbatim. Exit 2 indicates a usage or parse error and stops the run per §1.3.

**Neither gate allows overrides.** Even a `yes` answer requires ordinary delivery after a rejection. Report the downgrade and its cause.

The policy rejects joins because a linear chain would make the joining PR appear to depend on whichever parent came second.
Reviewers could not distinguish that apparent dependency from a real one.

Forks and disconnected tasks are not joins and never block.

## The PR order is the user's to set

Exit 0 prints an order that places dependencies first and chooses the lowest ID when several tasks are eligible. In interactive mode, show the order and let the user reorder tasks.
Under `--auto`, use a verified supplied order or default to the resolver's order.

Always verify the user's proposed order with the same script.

```bash
~/.claude/skills/implement/scripts/resolve-task-order.py --verify <plan-file> <task-ids> <candidate-order>
```

Keep `<task-ids>` identical to the gate call. Pass the user's reply as `<candidate-order>`.

A PR-label unit includes only its PR's tasks. Without the original scope, the resolver would flag every other PR's tasks as missing.

Exit 0 accepts the order. Exit 1 identifies each task placed before an in-scope parent. Show the diagnostic and ask again.

Exit 2 means the candidate dropped or repeated an id.

Only this step accepts a delivery-order preference. Task numbers in the plan do not determine delivery order.

A plan that numbered the library change before the contract change still ships contract-first if the user says so here.

## Branches for each task

**The first task uses the branch checked out in §3.1.** This is the current branch for `<task-ids>` or `<feat_branch>-pr<N>` for a PR label.

Every rule in [`pr-branch-creation.md`](pr-branch-creation.md) about resolving a unit's starting point still applies unchanged, diamond PR-level dependencies included.

**Later tasks** each get a branch cut from the previous task's tip, immediately before that task is dispatched:

```bash
git checkout -b <first-task-branch>-t<task-id>     # from the previous task's tip, i.e. current HEAD
```

Use a hyphen in `-t<id>`. Git cannot create `<first-task-branch>/t<id>` because `refs/heads/<first-task-branch>` already exists as a file.

Record each task's branch in that task's `tasks[]` entry in the state file, as `branch`.

Check for existing branches first per `pr-branch-creation.md`. A halted run may have left a branch behind. A fresh invocation must adopt it using `git checkout` without `-b`.

## Stacked mode is strictly sequential

Disable §5.4's parallel dispatch for the whole unit. Never load `git-worktrees`. If `--eligible-set` returns multiple IDs, use only the first in PR order.

Each task's branch is cut from the previous task's tip, so a task cannot start until the one before it has committed.

Parallel worktrees would leave two different starting points for the next task.

That loss of parallelism for independent tasks is why §1.2 requires explicit opt-in.

## Batch end

Follow [`stacked-by-task-batch-end.md`](stacked-by-task-batch-end.md) for pushing, opening a PR per task, running `gh stack link` and recording branches per task and per unit.

Every PR in the stack joins the run's watched set, so one watch covers the whole stack, per [`watch-after-push.md`](watch-after-push.md).

Wait until §8.1 to load the batch-end instructions. Compaction during task execution may discard an earlier read.
