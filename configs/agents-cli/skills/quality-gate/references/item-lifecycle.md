# Item lifecycle

After the merge in §4.1, convert the Scout, Side and Harness items in scope. Queue eligible deletions until all steps succeed for the entire group.

## Start of the run

Run `~/unix-utils/configs/agents-cli/scripts/prune-runtime.py skills/quality-gate/task-review-locks/` first.

## The drain scope

Limit the drain to this repo and branch. Before filtering by goal, [check origin](../../scout-review/SKILL.md) for every relevant pending Scout, including older off-goal Scouts without a run ID. Process Scout, Side and Harness items together if either condition holds.

- The item predates this drain and carries a review run ID.

- An older item without a run ID serves the goal or records a confirmed regression.

Exclude Harness items whose metadata records the kind as `confirmation-path`.

Report only the regression. Keep any unrelated inherited portion pending as a Scout outside the verdict and drain. Hold uncertain origin pending and record missing evidence in the ledger. Leave other excluded items untouched. Report other repos' or branches' items only as `left: <n> items from other reviews`.

List other items filed after the drain starts by ID in the verdict file. The next gate identifies them by run ID.

Keep Scouts discovered during triage, application, fix review or correction on the TaskList and leave them out of this verdict.

## Lock each item first

Before converting an item, take its [item lock](../scripts/lock-task.py) with `scripts/lock-task.py take --store skills/quality-gate/task-review-locks/ --item <id> --owner <run id> --rule heartbeat`.
- Skip the item if another run holds the lock.

- Renew the lock with `beat` during every silent wait. Treat the lock as released 30 minutes after the last heartbeat.

- Before writing any outcome for the item, or committing its Harness fix, run `check`.
  - Exit 3 means another run took the item over.
  - Write and commit nothing for it, and report `lost lock: #<id>`.

- Run `release` on every lock this run holds when it ends, whatever the outcome.

## Convert

Compare the pinned base and reviewed revision with the same inputs and conditions. Use the immediate parent for stacked PRs. Record both results. Reuse a matching Scout finding and preserve its task ID to avoid double selection.

Classify the demonstrated behavior with the [finding rubric](../../../formats/finding/FORMAT.md#severity) before applying task priority, drop rules or repair permissions. Carry the resulting severity through triage, offload and deletion.

- **New or worsened Scout or Side defect**. Report only the demonstrated regression as `[Important][scout]` regardless of a Recommended or Nit mark or repair permission. Separate inherited behavior.

- **Other items**. Use the second mark when consistent with the evidence. If missing or malformed, assign severity with the rubric and note "second mark missing" in the body.

- **Unchanged in-goal Scout or Side defect**. Add `[Pre-Existing][scout]` after severity for [separate selection](fix-judge.md), or write a `SKIPPED (<reason>)` line.
  - Keep the task live through triage and deferral, even when a duplicate or Nit limit removes its heading.

- **Side that requests work without identifying a defect**. Never write a finding. Append the request to `tasklist.md` through `offload-tasklist` and report `offloaded: work request #<id>`.

- **Harness**. Fix it during this run or write a finding tagged `[Harness]`, following [`harness-fixes.md`](harness-fixes.md).
  - A work-repo Harness is posted as a finding, never auto-fixed.
  - Only a personal-tooling Harness fix is committed, and only in the personal harness repo, never on the PR's branch.

For each remaining item, create a finding tagged `[scout]`. Confirm it once like other legs' findings and assign a confidence score for ranking under the nit cap.

## Drop rules

Use only the four drop reasons below for `SKIPPED (<reason>)` lines. Write one line per item.

- `SKIPPED (already fixed)`, `SKIPPED (duplicate of finding <n>)` and `SKIPPED (invalid: <evidence>)`.

- Use `SKIPPED (pre-existing Nit)` only for an unchanged inherited Scout or Side defect classified as Nit within the drain scope.

Put these lines and any dropped findings that came from tasks under `## Dropped`.
- When the Nit limit drops a task finding, name the task ID and the limit in one Dropped line. Apply the usual deletion safeguards.

## Write each outcome

When a finding includes an `item` field, `get-confirmed-findings.py` writes the Dropped line ending in `**Item**: #<task-id>`.

The script leaves the TaskList untouched. Apply the deletion rules below.

Include one `**Item**: #<task-id>` line outside code fences for each finding, `SKIPPED (...)` line, Dropped line, `offloaded: work request` line or done entry.

Put done entries under `## Items done` after all findings.

## Offload before deleting

Keep inherited tasks until an approved separate repair passes verification or an authorized offload succeeds. Reacquire the lock and recheck the live entry before a later update.

Append the following items to `tasklist.md` through `offload-tasklist`'s append path before deleting them.

- An authorized offload of an unresolved inherited defect. Include the verdict path, number, `finding_id` and `catch_position` when available.
  - The run that later fixes the issue reuses these identifiers in `record-learning`.

- It is a work request.

- The assessed severity is Important or Recommended and the item has neither a committed fix nor a surviving finding, such as a dropped finding or a `SKIPPED (invalid: <evidence>)` line.
  - The entry carries the reason and any confidence.

Verify the append by checking the success result for the new entry's name. Never read the append-only `tasklist.md`.
- A failed append keeps the item in the TaskList, reported as `kept: offload failed`.

## Delete only after the outcome is found

Delete an item only while holding its lock, after the entire drain succeeds and any required offload is confirmed.

First verify its outcome in the verdict file by finding its `**Item**: #<task-id>` line outside code fences.
- A `SKIPPED (duplicate of finding <n>)` reason never counts as item `#<n>`'s outcome. A duplicate under `#14` without an `**Item**: #12` line still leaves `#12` in place.

- An item that fails the check stays, reported as `kept: outcome not found`, because deleting it loses it for good.

## What stays in the TaskList

Keep locked items reported as `kept:` (`offload failed` or `outcome not found`) or `lost lock:`. A lifecycle FAIL leaves all items in place.

A `review DIDN'T RUN` deletes no item.
