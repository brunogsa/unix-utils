# Confirm each leg's verdict file

Read this in §4.1 after a leg's verdict file is complete and before the merge: how to confirm each finding, size the chunks, and handle a failed confirmation.

## Run the confirmation

Run one background confirmation per leg verdict file, once per attempt, by an agent other than the one that raised the findings.

Use the [verdict writer's candidate evaluation rubric](../../write-review-verdict/SKILL.md) against the prepared diff and evidence. This is the independent confirmation pass for quality-gate.

- It gives every finding of that file a verdict with evidence and a confidence in 0.0 to 1.0.

- Confirm every leg's file whatever the diff size - a diff of 90 added lines gets no skip.

- A review check whose own confidence in a finding is under 80% drops it and writes one Dropped line, never a question.

- For a former-base finding, cite PR metadata for the pinned target, default branch and cited parent's merge state. Mark unavailable evidence unknown.

  Record whether the reference directs readers to the wrong diff or action.

Split the file into chunks of 32 findings per confirmation dispatch.

- The measured basis: one confirmation agent ruled 39 findings in 35 tool calls and 138.6k tokens, so context binds before the turn cap does.

- Use 20 findings per chunk when no measurement exists.

## Count a confirmation as failed

Treat each of these as a failed confirmation, and merge nothing from it:

- Fewer verdicts than findings, so a partial confirmation.

- A verdict with no confidence.

- A confidence outside 0.0 to 1.0, such as `65`.

- A stop at the turn cap.

- A run that stalls 16 minutes past its last output.

## Retry and diagnose

Retry a failed confirmation once. While any file is unconfirmed, no merged verdict exists.

- A retry that succeeds → merge that leg's findings under the retry's verdicts, and file no `[Harness]` item.

- A turn-cap stop → the retry confirms the findings in two halves, so every finding still gets a verdict.
  - A file with exactly one finding is not split: count the retry as a failed attempt and go to the diagnosis below.
  - Halve once only.

- A retry that never returns counts as a failed retry.

When the retry fails too, diagnose the failing confirmation first, then:

- Diagnosis finds no defect, such as a dropped network connection mid-call → file no `[Harness]` item and retry once more.
  - When that retry succeeds, the merge goes ahead with no `review FAIL` line.

- Diagnosis finds a defect, such as one in the confirming agent's prompt → file a `[Harness]` item for it and fix it per [`harness-fixes.md`](harness-fixes.md), then retry the confirmation once.

## When the fix and its retry fail

The `[Harness]` fix itself can fail, such as tests left red.

- The final retry succeeds → raise the item as an `[Important][Harness][scout]` finding in the verdict file, carrying its failure reason and log path.
  - It takes no nit-cap slot and gets no confirmation.
  - No run-failure report lists it.

- The final retry fails too → end the run as `review FAIL: confirmation of <leg> failed`, with no merged verdict.
  - The run-failure report lists the unfixed `[Harness]` item, its failure reason and its log path.
  - No verdict file holds a finding for it.

- The failing leg is the item lifecycle → keep the merged verdict file, marked `review FAIL`, and release every lock the run holds.
  - No fix step addresses that file.
  - The TaskList still holds every item, including one whose fix the run already committed and whose done entry sits in the kept file.
  - The next run records that already-fixed item as `SKIPPED (already fixed)`.
