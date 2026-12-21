# Item lifecycle

After the merge in §4.1, convert the Scout, Side and Harness items in scope. Queue eligible deletions until all steps succeed for the entire group.

## Start of the run

Run `~/unix-utils/configs/agents-cli/scripts/prune-runtime.py skills/quality-gate/task-review-locks/` first.

## The drain scope

The drain is the set of tasks this run processes together. Include Scout, Side and Harness items if they meet either condition.

- The TaskList metadata includes a review run ID, the item predates this drain and it belongs to this run's repo and branch.

- The item is an older in-goal item with no run ID. Apply [the Scout classification rules](../../scout-review/SKILL.md) to all three kinds.

Exclude Harness items whose metadata records the kind as `confirmation-path`.

Leave out-of-scope items untouched. Report other repos' or branches' items only as `left: <n> items from other reviews`.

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

An item's second mark (`[Important]`, `[Recommended]`, `[Nit]`) becomes the finding's severity.
- If the second mark is missing or malformed, use the [Scout mark definitions](../../task-standards/SKILL.md) to assign severity before applying any drop rule.
  The finding body notes "second mark missing".

Decide how to handle each item based on its kind and where the defect arose.

- **Scout about an issue this change introduced**. Write a finding at the marked severity without `[Pre-Existing]`, or a `SKIPPED (<reason>)` line.

- **Side about a defect this change introduced**. Write a finding at the marked severity and tag it `[scout]`. The fix step selects it for this PR.

- **Scout or Side defect already on the default branch**. Write a `[Pre-Existing]` finding, such as `[Important][Pre-Existing][scout]`, or a `SKIPPED (<reason>)` line.
  - When it is unclear whether the defect is already on the default branch, the finding gets no marker.
  - Still convert an `[Important]` Scout even if the diff never reaches its module. Reach alone never justifies dropping an item.

- **Side that requests work without identifying a defect**. Never write a finding. Append the request to `tasklist.md` through `offload-tasklist` and report `offloaded: work request #<id>`.

- **Harness**. Fix it during this run or write a finding tagged `[Harness]`, following [`harness-fixes.md`](harness-fixes.md).
  - A work-repo Harness is posted as a finding, never auto-fixed.
  - Only a personal-tooling Harness fix is committed, and only in the personal harness repo, never on the PR's branch.

For each remaining item, create a finding tagged `[scout]`. Confirm it once like other legs' findings and assign a confidence score for ranking under the nit cap.

## Drop rules

Use only the four drop reasons below for `SKIPPED (<reason>)` lines. Write one line per item.

- `SKIPPED (already fixed)`, `SKIPPED (duplicate of finding <n>)` and `SKIPPED (invalid: <evidence>)`.

- Use `SKIPPED (pre-existing Nit)` only for a `[Nit]` Scout or `[Nit]` Side defect already on the default branch and within the drain scope.

Put these lines and any dropped findings that came from tasks under `## Dropped`.
- If the Nit limit drops a finding that came from a task, delete the item and leave one Dropped line naming its task ID and the Nit limit as the reason.

## Write each outcome

When a finding includes an `item` field, `get-confirmed-findings.py` writes the Dropped line ending in `**Item**: #<task-id>`.
The script leaves the TaskList untouched. Apply the deletion rules below.

Include one `**Item**: #<task-id>` line outside code fences for each finding, `SKIPPED (...)` line, Dropped line, `offloaded: work request` line or done entry.
Put done entries under `## Items done` after all findings.

## Offload before deleting

In the following cases, append the item to `tasklist.md` through `offload-tasklist`'s append path before deleting it.

- It became a `[Pre-Existing]` finding, with a pointer to the verdict file, the finding number, and the finding's `finding_id` and `catch_position`.
  - [Why] The run that later fixes the issue reuses these identifiers in `record-learning`.

- It is a work request.

- It is an `[Important]` or `[Recommended]` item deleted with neither a committed fix nor a surviving finding, such as a dropped finding or a `SKIPPED (invalid: <evidence>)` line.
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
