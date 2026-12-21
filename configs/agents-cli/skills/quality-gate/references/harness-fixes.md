# Harness fixes

Read this from the Harness bullet of [`item-lifecycle.md`](item-lifecycle.md). Try to fix each Harness item in scope. Allow one retry and limit how long you wait for machine resources.

By the end of the run, each item in scope has either a committed fix listed as done or a finding.

## When not to fix

Raise a finding at the item's severity and append `[Harness]`, as in `[Important][Harness][scout]`, in the following cases.

- On a `/pr-review` run, post work-repo Harness items as findings. Never auto-fix them.

- If the target file already has uncommitted edits, commit nothing and raise the finding with the reason `not run: target file has uncommitted edits`.

- The fix fails twice or the machine never has enough resources in the allotted time (see below).

Commit fixes only in the personal harness repo, never on a teammate's PR branch.

## Check first

Run `check` on the item's lock before the fix and again before the commit.

- If a crash left the item in the TaskList after the fix was committed, skip the commit.
  - Write `SKIPPED (already fixed)` under `## Dropped` and delete the item.

## Route the fix

- A fix that changes only prose goes to `direct-coder` with that file's checker command, never to the TDD chain.
  - The commit lands only after the checker command exits 0.

- For code changes, follow the [TDD chain](../../test-driven-development/SKILL.md). Run `tdd-test-writer`, `tdd-red-verifier`, then `tdd-green-coder`.

## Headroom budget

Before every attempt, run `check-machine-headroom.py --wait`.

- A refusal (exit 2) counts as no attempt.

- Each item has one 30-minute budget, counted from its first headroom wait.
  - A later refusal, such as `run-tests.py` exiting 2 after a GO, keeps counting from that same start.

- Print progress in the main session while polling the gate.

- When the budget runs out with no GO, the fix fails with the reason `not run: no headroom`.

## One retry

An attempt fails if the fix exits 1, a TDD step reports "blocked" or the fix subagent produces no output for 16 minutes. Kill a stalled subagent.

- Retry a failed first attempt once.

- A retry that succeeds is committed and listed as done.

- A second failure raises a finding at the item's second mark's severity, such as `[Important][Harness][scout]`.
  - Its body carries the failure reason and the log path.
  - Give the failing tests, the reason a step was blocked, the stall, or `not run: no headroom`.
  - Exclude that finding from the list of fixes to apply. Do not list the fix as done in the verdict.

- Once the verdict records the outcome, queue the item for deletion. Keep the live task until the run successfully processes all items in scope.

## Rate limits

A model call that keeps returning a rate limit past the 30-minute budget ends the run as `review DIDN'T RUN: rate limited`, never `review FAIL`. File no Harness item for it.

## Report the result

- List a committed fix under `## Items done` with its `**Item**: #<task-id>` line.

- If the commit lands on the branch under review, list its SHA in the verdict's "Human attention" section.
  - Identify it as a Harness commit made after all legs read the tree.
  - Exclude the commit from findings and from the Nit limit.

- When a work-repo run commits a fix in this repo, the commit message names the work repo only as `<work-repo>`.
  - Every rule example the fix adds uses `<work-repo>` and `<org>`.
  - Never write a real work-repo name, path or ticket.
