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

## Layer branches

For the first layer, apply §3.1 and the [PR base rules](pr-branch-creation.md), including all required parents.

For each later layer, recheck the preceding layer's accepted tip. Use [git-worktrees](../../git-worktrees/SKILL.md) to reserve, create and inspect a separate PR checkout at that commit. Name the new branch `<layer-1-branch>-t<task-id>` and record its publication destination.

Use a hyphen in `-t<id>`. Git cannot create `<layer-1-branch>/t<id>` because `refs/heads/<layer-1-branch>` already exists as a file.

Reserve the layer's PR checkout, private task checkout and peak helper slots together under §1.4. Record both owners, slots, paths, branches and verified tips in the worker roster in `notes.md` by task ID.

Keep `tasks[].branch` set to the layer's PR branch for publication. Set `tasks[].worktree_path` to the private checkout and verify its branch against the roster before dispatch. Integrate only into the layer's PR branch under §5.1.

Reconcile these records, live workers, reservations, bases, tips and drafts on resume. Preserve unrelated branches and checkouts on collision.

## Stacked mode is strictly sequential

Before §2, count open layers and those awaiting publication on this chain. Declare the next consecutive tasks in confirmed order that fit within four as one batch. If none fit, hold the queue. Keep the complete plan, order, dependencies and verified prerequisites in the run records.

Seed every requested task. Record the admitted IDs and pending queue in `notes.md`. For §2.3 through §8 use only the declared batch as the execution unit, including `tasks[]`, checks and gates. Never shrink the batch after dispatch.

Set [`stack.order`](multi-pr-options.md#stack-state) before [enrollment](supervision.md#supervise-a-run). For a labeled stack, verify the private `publication_plan` lists exactly the admitted IDs for that label. Preserve all required parents and their order. Keep the complete source plan intact.

Apply all readiness and launch checks. Dispatch only the next ID in `stack.order` when eligible, even if another ID sorts first. Wait for acceptance before starting the next layer. Never run layers in parallel.

After the user merges a parent, recheck the remaining bases, diffs, checks and reviews before resuming. Never merge a PR to free a layer without permission.

## Batch end

Run [batch end](stacked-by-task-batch-end.md) from the highest admitted layer's checkout. Publish only admitted layers and reuse verified drafts on resume. Record the unit's final branch only after its last layer.

Every PR in the stack joins the run's watched set, so one watch covers the whole stack, per [`watch-after-push.md`](watch-after-push.md).

Wait until §8.1 to load the batch-end instructions. Compaction during task execution may discard an earlier read.
