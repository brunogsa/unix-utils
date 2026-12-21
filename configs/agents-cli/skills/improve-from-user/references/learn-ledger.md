# Learn ledger - skip items a prior run decided

Load this at the end of step 1 and again at step 7. Both modes skip source items an earlier run already decided.

`scripts/learn-ledger.py` tracks earlier decisions. Both commands read a JSON array on stdin with elements of the form `{"origin", "verbatim", ...}`.

- `learn-ledger.py unseen` prints the items not yet in the ledger, in input order, and reports `learn-ledger: dropped N already-handled item(s)` on stderr.
- `learn-ledger.py add --verdict <applied|rejected|covered|dropped>` appends the items, idempotently.

The key is a sha256 of `origin` plus the whitespace-normalized `verbatim`, so an edited marker or comment is learned again.

The ledger is `~/.claude/state/learn-ledger.jsonl` (override with env `LEARN_LEDGER`).

- Keep the ledger local and unversioned because it contains work-repo PR URLs and this repo is public.

## Origin per mode

Unlike the item's `Source` field, the origin omits line numbers so edits that move lines do not change the key's origin.

| Mode | Origin |
|---|---|
| Session-sweep | `<session-id>#<turn timestamp>` - the transcript file name without `.jsonl`, plus the `#### turn @ <ts>` value from the extractor |

- Session-sweep mode: the extractor emits no message uuid, only the session file path and a timestamp per turn.
  - The pair is stable across re-runs and compactions, since compaction only appends.

## Filter at the end of step 1

Pipe every item through `unseen`, keyed on its origin and Verbatim, and drop what it removes.

Report the dropped count. When nothing is left, SKILL.md's zero-items rule stops the run.

- A repeat run on the same session must skip lessons the user already decided.

## Record at each final verdict

Run `add` the moment an item gets its final verdict, never in one batch at the end:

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

See `batch-run-recovery.md` in this folder for stopped or overlapping runs, deferred clusters, failed landings and how to find earlier landings.
