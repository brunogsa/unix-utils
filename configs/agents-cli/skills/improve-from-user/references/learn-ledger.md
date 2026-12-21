# Learn ledger - skip items a prior run decided

Load this at the end of step 1 and again at step 7. Both modes skip source items an earlier run already decided.

`scripts/learn-ledger.py` tracks earlier decisions. Both commands read a JSON array on stdin with elements of the form `{"origin", "verbatim", ...}`.

- `learn-ledger.py unseen` prints the items not yet in the ledger, in input order, and reports `learn-ledger: dropped N already-handled item(s)` on stderr.
- `learn-ledger.py add --verdict <applied|rejected|covered|dropped>` appends the items. Running it again adds no duplicates.

The script computes a SHA-256 key from `origin` and `verbatim` after normalizing whitespace in the quote. Changing a marker's or comment's wording makes it eligible for review again.

The ledger defaults to `~/.claude/state/learn-ledger.jsonl`. Set the environment variable `LEARN_LEDGER` to choose another path.

- Keep the ledger local and unversioned because it contains work-repo PR URLs and this repo is public.

## Origin per mode

Keep line numbers in the item's `Source` field. Omit them from the origin so moving lines leaves the key unchanged.

| Mode | Origin |
|---|---|
| Session-sweep | `<session-id>#<turn timestamp>` - the transcript file name without `.jsonl`, plus the `#### turn @ <ts>` value from the extractor |

- In session-sweep mode the extractor gives you the session file path and each turn's timestamp. It provides no message UUID.
  - Both values stay the same across runs because compaction only appends to the transcript.

## Filter at the end of step 1

Pipe every item through `unseen` using its origin and Verbatim text as the key. Keep only the items it returns.

Report the dropped count. When nothing is left, SKILL.md's zero-items rule stops the run.

- A repeat run on the same session must skip lessons the user already decided.

## Record at each final verdict

Run `add` the moment an item gets its final verdict. Never wait to record all verdicts at the end.

- `applied`: the user approved the item and the edit landed.
- `rejected`: the user declined it.
- `covered`: filed as Already Covered.
- `dropped`: dropped in step 2 or 4 as a one-off, or as repo-specific in a unix-utils sweep.

Record every feedback item in the cluster, including those the title omits.

- If the session stops early, the next run can pick up every undecided item.

Never record items awaiting approval or deferred by the user.

## Script failure

On a nonzero exit, report the error. If filtering failed, continue with unfiltered items. If recording failed, skip that call.

- Treating everything as seen would silently discard feedback.

## Batch run

In batch mode, follow `learning-batch.md`.
### Batch run recovery

See `batch-run-recovery.md` in this folder for interrupted or overlapping runs, postponed decisions, failed changes and how to find changes earlier runs made.
