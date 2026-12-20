# Harness fixes

Read this from the Harness bullet of [`item-lifecycle.md`](item-lifecycle.md): a run fixes each Harness item of its drain scope itself, with one retry and a headroom budget, instead of leaving it as a finding.

A run that ends leaves each Harness item of its drain scope either fixed, committed and listed as done, or raised as a finding.

## When not to fix

Raise the item as a finding at its mark, tagged `[Harness]` after it, such as `[Important][Harness][scout]`, in these cases:

- A work-repo Harness on a `/pr-review` run: post it as a finding, never auto-fix it.

- The file the fix must change already has uncommitted edits: commit nothing and raise the finding with the reason `not run: target file has uncommitted edits`.

- The fix fails twice, or gets no headroom (see below).

The fix commits only in the personal harness repo, never on a teammate's PR branch.

## Check first

Run `check` on the item's lock before the fix and again before the commit.

- A Harness fix already committed whose item is still in the TaskList, after a crash, is not committed again.
  - Write `SKIPPED (already fixed)` under `## Dropped` and delete the item.

## Route the fix

- A fix that changes only prose goes to `direct-coder` with that file's checker command, never to the TDD chain.
  - The commit lands only after the checker command exits 0.

- A fix that changes code goes through the [TDD chain](../../test-driven-development/SKILL.md): `tdd-test-writer`, `tdd-red-verifier`, then `tdd-green-coder`.

## Headroom budget

Before every attempt, run `check-machine-headroom.py --wait`.

- A refusal (exit 2) counts as no attempt.

- Each item has one 30-minute budget, counted from its first headroom wait.
  - A later refusal, such as `run-tests.py` exiting 2 after a GO, keeps counting from that same start.

- Print progress in the main session while polling the gate.

- When the budget runs out with no GO, the fix fails with the reason `not run: no headroom`.

## One retry

An attempt fails when the fix exits 1, any step of the TDD chain reports "blocked", or the fix subagent stalls 16 minutes past its last output (kill it).

- Retry a failed first attempt once.

- A retry that succeeds is committed and listed as done.

- A second failure raises a finding at the item's second mark's severity, such as `[Important][Harness][scout]`.
  - Its body carries the failure reason and the log path.
  - The reason is the red tests, the blocked reason, the stall, or `not run: no headroom`.
  - The fix step's apply list leaves that finding out, and the verdict file does not list the fix as done.

- Queue the item for lifecycle deletion after its outcome is in the verdict. Retain the live task until the entire drain succeeds.

## Rate limits

A model call that keeps returning a rate limit past the 30-minute budget ends the run as `review DIDN'T RUN: rate limited`, never `review FAIL`. File no Harness item for it.

## Report the result

- List a committed fix under `## Items done` with its `**Item**: #<task-id>` line.

- When the commit lands on the branch under review, list its sha in the verdict's "Human attention" section.
  - The line says it is a Harness commit landed after every leg read the tree.
  - It is not a finding and takes no nit-cap slot.

- When a work-repo run commits a fix in this repo, the commit message names the work repo only as `<work-repo>`.
  - Every rule example the fix adds uses `<work-repo>` and `<org>`.
  - Never write a real work-repo name, path or ticket.
