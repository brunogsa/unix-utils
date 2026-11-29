# Outcome reopening and failures

How an outcome is reopened, how a missing-evidence ruling is recorded, and which runs write no outcome. The marks are in `mark-grammar.md` and the record fields are in `outcome-record.md`, both in this folder.

## Reopening and missing evidence

- Writing an outcome line consumes the finding's mark, so a mark beside an outcome line was written after it.

- Reopen a `SKIPPED` finding when the developer writes `AI!:` or `AI:` on it, and write a new record with the same `finding_id` and a `supersedes` field pointing to the old one.
  - [Why] The old record may already be consumed, so the new one carries the link itself.

- Reopen a judge's `SKIPPED` or `INVALID` on `AI!:` or `AI:` the same way, and carry the judge's ruling in `overruled`.
  - [Why] The learning step needs to see the judge was wrong, and the ruling is the only place that says so.

  - [Example] `AI: <note>` on an `INVALID`: the judge acts on the note, and the new record still carries the `INVALID` ruling in `overruled`.

- On `AI?:` over a judge's ruling, the judge answers in the verdict file, the ruling stands, and the queue gains no record.
  - [Why] A question changes no outcome, so there is nothing new to record.

- On a pull request finding, a reopened outcome also gets a second reply on the source thread naming the new `APPLIED` outcome.
  - [Why] The thread already holds the first reply, and the reader there must see it changed.

- Still record an `INVALID`, or a `SKIPPED` the AI judge wrote, that has no evidence below it, with `no_evidence` set.
  - [Why] Dropping the record would lose the ruling, and the flag tells a reader the ruling is unsupported.

  - [Example] `INVALID (duplicate of finding 2)` with nothing below it records outcome `INVALID` and `no_evidence`.

  - [Example] A developer's `AI: not worth it` reads `SKIPPED (not worth it)` and has no `no_evidence` flag.

## Runs that produce no outcome

- Write no verdict file and no record for a run with zero inputs, and say the run found no inputs.
  - [Why] An empty file or record would claim a decision nobody made.

- When an apply fails, write no record, keep the finding's mark, name it as failed in the run report, and retry it on the next run.
  - [Why] A failed apply is not an outcome, and the kept mark is what lets the next run find it.

  - [Example] Red tests, a coder that stalls or hits its turn cap, code that moved, and fix verification saying "not solved" each count as a failed apply.

- When a judge dispatch errors, stalls or hits its turn cap, handle it the same way: no record, mark kept, named as failed, retried next run.
  - [Why] No ruling came back, so nothing can be recorded.

## Sites file missing

- When `get-fix-apply-list.py --sites` exits 1 with `sites file missing: <path>`, fix nothing for that finding.
  - Its outcome is a failed apply reading `needs the site file <path> to retry`.
  - [Why] Fixing only the sites the body lists would leave the rest of the bug class broken while the finding reads as done.

  - The finding keeps its mark and the next run retries it once the file exists; other findings in the run are unaffected.

- Treat a judge ruling as a judge failure, with the same handling, when it is `SKIPPED` with no reason or is none of `APPLIED`, `SKIPPED`, `INVALID` or cannot decide.
  - [Why] An unreadable ruling would otherwise land in the queue as a decision the judge never made.

  - [Example] `SKIPPED ()` for finding 2 leaves it with no outcome line, its mark kept, and the report names it as a judge failure.

## Append failures

- On exit 1 (failed queue write), warn naming every finding whose append failed, listed together in the run's report, and do not fail the run.
  - [Why] Only the learning record is lost, and the warning keeps that visible.

- Still apply the finding and post its reply after a failed append.
  - [Why] The developer's fix must not wait on the learning queue.

- Leave an `address-ai-comments` code-file marker unstripped after a failed append.
  - [Why] The strip comes only after the record exists (`../../address-ai-comments/references/marker-lifecycle.md`, "Order of writes"), so the next run finds the marker.

- On exit 2 (bad input), report an input error naming the finding, not a queue failure.
  - [Why] The skill built a bad record, and retrying the write cannot fix it.

- Never append a second record, or re-handle the finding, for a finding that already has an outcome line, even after the store deleted its day file.
  - [Why] The outcome line proves the finding was handled; a deleted day file does not undo that.

- Except the one missing record for a finding whose code-file marker is still in its file: write that record once, strip the marker, and apply nothing.
  - [Why] The marker means the first append failed, so only the record is missing.
