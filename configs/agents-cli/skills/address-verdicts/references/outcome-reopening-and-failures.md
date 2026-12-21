# Outcome reopening and failures

Use the [verdict outcome rules](../SKILL.md#verdict-selection-and-reopening) to reopen a finding. Send the [learning record](../../../formats/learning-record.md) to [record-learning](../../record-learning/SKILL.md).

## Reopening and missing evidence

- Writing an outcome line removes the finding's mark. A mark beside an outcome line came later.

- Reopen a `SKIPPED` finding when the developer adds `AI!:` or `AI:`. Write a new record with the same `finding_id` and point `supersedes` to the old record.
  - [Why] The old record may already be consumed, so the new one carries the link itself.

- Reopen a judge's `SKIPPED` or `INVALID` on `AI!:` or `AI:` the same way, and carry the judge's ruling in `overruled`.
  - [Why] The learning step needs to see the judge was wrong, and the ruling is the only place that says so.

  - [Example] If someone adds `AI: <note>` to an `INVALID` finding, the judge acts on the note. The new record keeps the `INVALID` ruling in `overruled`.

- On `AI?:` over a judge's ruling, the judge answers in the verdict file, the ruling stands, and the queue gains no record.
  - [Why] A question changes no outcome, so there is nothing new to record.

- In `address-pr-comments` only, a reopened pull request finding also gets a second reply on its source thread naming the new `APPLIED` outcome.
  - [Why] The thread already holds the first reply, and the reader there must see it changed.

- Even without evidence below the outcome, record an `INVALID` or a `SKIPPED` the AI judge wrote. Set `no_evidence` in these cases.
  - [Why] Dropping the record would lose the ruling, and the flag tells a reader the ruling is unsupported.

  - [Example] `INVALID (duplicate of finding 2)` with nothing below it records outcome `INVALID` and `no_evidence`.

  - [Example] A developer's `AI: not worth it` reads `SKIPPED (not worth it)` and has no `no_evidence` flag.

## Runs that produce no outcome

- Write no verdict file and no record for a run with zero inputs, and say the run found no inputs.
  - [Why] An empty file or record would claim a decision nobody made.

- When an apply fails, write no record, keep the finding's mark, name it as failed in the run report, and retry it on the next run.
  - [Why] A failed apply is not an outcome, and the kept mark is what lets the next run find it.

  - [Example] Red tests, a coder that stalls or hits its turn cap, code that moved, and fix verification saying "not solved" each count as a failed apply.

- If the judge errors, stalls or runs out of turns, write no record. Keep the mark, report the failure and retry next run.
  - [Why] No ruling came back, so nothing can be recorded.

## Sites file missing

- When `get-fix-apply-list.py --sites` exits 1 with `sites file missing: <path>`, fix nothing for that finding.
  - Its outcome is a failed apply reading `needs the site file <path> to retry`.
  - [Why] Fixing only the sites in the body would leave other sites broken while reporting success.

  - Keep the mark and retry on the next run once the file exists. Continue with other findings.

- Treat `SKIPPED` without a reason or an unrecognized ruling as a judge failure. Recognized rulings are `APPLIED`, `SKIPPED`, `INVALID` and cannot decide.
  - [Why] An unreadable ruling would otherwise land in the queue as a decision the judge never made.

  - [Example] `SKIPPED ()` for finding 2 leaves it with no outcome line, its mark kept, and the report names it as a judge failure.

## Append failures

- On exit 1 (failed queue write), list all affected findings together in a warning in the run report. Do not fail the run.
  - [Why] Only the learning record is lost, and the warning keeps that visible.

- Still apply the finding after a failed append. In `address-pr-comments`, post the reply.
  - [Why] The developer's fix must not wait on the learning queue.

- If the append fails, keep the `address-ai-comments` marker in the code file.
  - [Why] Recording before stripping leaves the marker available for retry after a failed write.

- On exit 2 (bad input), report an input error naming the finding, not a queue failure.
  - [Why] The skill built a bad record, and retrying the write cannot fix it.

- If the finding already has an outcome line, never append a second record or process it again, even if the store deleted its day file.
  - [Why] The outcome line proves the finding was handled even if the day file is gone.

- If the code-file marker remains in the file, write the missing record once and strip the marker. Apply nothing.
  - [Why] The marker means the first append failed, so only the record is missing.
