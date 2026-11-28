# Item lifecycle

Read this in §4.1, right after the legs' merge passes: it turns each `[Scout]`, `[Side]` and `[Harness]` TaskList item of the drain scope into a finding, a `SKIPPED (<reason>)` line or an offload, and removes the item only once its outcome is in the verdict file.

A run without this step leaves every Scout, Side and Harness item filed in the TaskList.

## Start of the run

Run `~/.claude/scripts/prune-runtime.py skills/quality-gate/task-review-locks/` first.

## The drain scope

The drain scope is the items of the three kinds that are either of these:

- carrying any review run's id in their TaskList metadata, filed before this drain starts, and recorded for this run's repo and branch;

- older items with no run id that the in-goal check in [`scout-leg.md`](scout-leg.md) "Classify" ties to this diff, widened from Scouts to all three kinds ("When in doubt, off-goal" stays).

Excluded: a Harness item whose metadata records its kind as `confirmation-path`.

Everything outside the scope stays untouched, and no conversion rule applies to it, the `SKIPPED (pre-existing Nit)` rule included.

An item raised by a review run of another repo or branch is untouched and never mentioned in the verdict file, a GitHub review or `tasklist.md`; report them as one line, `left: <n> items from other reviews`.

An item filed after the drain starts is listed by id in the verdict file; the next run picks it up through its run id.

## Lock each item first

Before converting an item, take its lock: `scripts/lock-task.py take --store skills/quality-gate/task-review-locks/ --item <id> --owner <run id> --rule heartbeat`.
- A refusal means another run holds it: skip the item.

- Renew the lock with `beat` during every silent wait; a lock whose heartbeat is 30 minutes old is stale and counts as released.

- Before writing any outcome for the item, or committing its Harness fix, run `check`.
  - Exit 3 means another run took the item over.
  - Write and commit nothing for it, and report `lost lock: #<id>`.

- Run `release` on every lock this run holds when it ends, whatever the outcome.

## Convert

An item's second mark (`[Important]`, `[Recommended]`, `[Nit]`) becomes the finding's severity.
- A missing or malformed second mark gets its severity now, by the global CLAUDE.md mark definitions, before any drop rule, and the finding body notes "second mark missing".

Then route by kind and by where the defect lives:

- **Scout the reviewed change introduced**: a plain finding at its mark, with no `[Pre-Existing]` marker, or a `SKIPPED (<reason>)` line.

- **Side whose defect the reviewed change introduced**: a plain finding at its mark, tagged `[scout]`, that the fix step selects for applying in this PR.

- **Scout, or Side with a defect, already on the default branch**: a `[Pre-Existing]` finding, such as `[Important][Pre-Existing][scout]`, or a `SKIPPED (<reason>)` line.
  - When it is unclear whether the defect is already on the default branch, the finding gets no marker.
  - Reach is not a drop rule: an `[Important]` Scout in a module the diff never reaches is still converted.

- **Side that is a work request with no defect**: never a finding. Append it to `tasklist.md` through `offload-tasklist` and report `offloaded: work request #<id>`.

- **Harness**: fixed in this run, or a finding tagged `[Harness]`, per [`harness-fixes.md`](harness-fixes.md).
  - A work-repo Harness is posted as a finding, never auto-fixed.
  - Only a personal-tooling Harness fix is committed, and only in the personal harness repo, never on the PR's branch.

Every other item becomes a finding that is confirmed once like any leg's findings, given a confidence the nit cap can rank, and tagged `[scout]`.

## Drop rules

An item becomes a `SKIPPED (<reason>)` line only through the drop rules any finding gets, one line per item, from these four reasons:

- `SKIPPED (already fixed)`, `SKIPPED (duplicate of finding <n>)` and `SKIPPED (invalid: <evidence>)`.

- `SKIPPED (pre-existing Nit)`: a `[Nit]` Scout or `[Nit]` defect Side already on the default branch, inside the drain scope only.

These lines, and any dropped item-derived finding, go under `## Dropped`.
- When the nit cap drops an item-derived Nit, delete the item and leave one Dropped line with its task id and a reason naming the nit cap.

## Write each outcome

`get-confirmed-findings.py` writes the Dropped line of an item-derived finding, ending in its `**Item**: #<task-id>` line, when the finding carries an `item` field. It never touches the TaskList: the deletion rules below still apply to that line.

Every outcome carries one `**Item**: #<task-id>` line outside code fences: a finding, a `SKIPPED (...)` line, a Dropped line, an `offloaded: work request` line, or a done entry under `## Items done` after every finding.

## Offload before deleting

Append the item to `tasklist.md` through `offload-tasklist`'s append path, before deleting it, in these cases:

- It became a `[Pre-Existing]` finding, with a pointer to the verdict file and the finding number, and the finding's `finding_id` and `catch_position` written next to that pointer.
  - [Why] A later run that fixes the entry writes its record under that same identity, so the latest-wins merge closes the Pre-Existing learning (`../../address-verdicts/references/outcome-record.md`).

- It is a work request.

- It is an `[Important]` or `[Recommended]` item deleted with neither a committed fix nor a surviving finding, such as a dropped finding or a `SKIPPED (invalid: <evidence>)` line.
  - The entry carries the reason and any confidence.

The append step's own success result, naming the entry it appended, is the check. Never read `tasklist.md`, because it is append-only.
- A failed append keeps the item in the TaskList, reported as `kept: offload failed`.

## Delete only after the outcome is found

Delete an item from the TaskList only after its outcome is found in the verdict file by its `**Item**: #<task-id>` line outside code fences.
- A `SKIPPED (duplicate of finding <n>)` reason never counts as item `#<n>`'s outcome: a duplicate line under `#14` with no `**Item**: #12` line still leaves `#12` kept.

- An item that fails the check stays, reported as `kept: outcome not found`, because deleting it loses it for good.

## What stays in the TaskList

Of the items the run locked, only these remain: items reported as `kept:` (`offload failed` or `outcome not found`), items reported as `lost lock:`, and every item a lifecycle FAIL leaves in place.

A `review DIDN'T RUN` deletes no item.
