# Confirm each leg's verdict file

Read this in §4.1 after a leg finishes its verdict file and before merging. It explains how to confirm findings, size chunks and handle failed confirmations.

## Run the confirmation

Run one background confirmation per leg verdict file, once per attempt, by an agent other than the one that raised the findings.

Use the [verdict writer's candidate evaluation rubric](../../write-review-verdict/SKILL.md) against the prepared diff and evidence. This is the independent confirmation pass for quality-gate.

- Give every finding in the file a verdict, evidence and a confidence score between 0.0 and 1.0.

- Confirm every leg's file regardless of diff size, even for a diff with 90 added lines.

- If a check has less than 80% confidence in a finding, drop it and write one Dropped line. Never turn it into a question.

- For a former-base finding, cite PR metadata for the pinned target, default branch and cited parent's merge state. Mark unavailable evidence unknown.

  Record whether the reference directs readers to the wrong diff or action.

Split the file into chunks of 32 findings per confirmation dispatch.

- One confirmation agent judged 39 findings in 35 tool calls and 138.6k tokens. The context limit came before the turn cap.

- Use 20 findings per chunk when no measurement exists.

## Count a confirmation as failed

Treat each of these as a failed confirmation, and merge nothing from it:

- A partial confirmation with fewer verdicts than findings.

- A verdict with no confidence.

- A confidence outside 0.0 to 1.0, such as `65`.

- A stop at the turn cap.

- A run that stalls 16 minutes past its last output.

## Retry and diagnose

Retry a failed confirmation once. While any file is unconfirmed, no merged verdict exists.

- If the retry succeeds, merge the leg's findings using the retry's verdicts. File no `[Harness]` item.

- If the first attempt hit the turn cap, split the findings in half for the retry so each gets a verdict.
  - If the file has only one finding, count the retry as failed without splitting and proceed to diagnosis.
  - Halve once only.

- A retry that never returns counts as a failed retry.

If the retry also fails, diagnose the failure before deciding how to proceed.

- If the diagnosis finds no defect, as with a network disconnect during a call, retry once more without filing a `[Harness]` item.
  - When that retry succeeds, the merge goes ahead with no `review FAIL` line.

- If you find a defect, such as an error in the confirmation prompt, file a `[Harness]` item and fix it per [`harness-fixes.md`](harness-fixes.md). Retry the confirmation once.

## When the fix and its retry fail

The `[Harness]` fix itself can fail, such as tests left red.

- If the final retry succeeds, raise an `[Important][Harness][scout]` finding in the verdict file. Include the failure reason and log path.
  - It takes no nit-cap slot and gets no confirmation.
  - No run-failure report lists it.

- If the final retry also fails, end the run as `review FAIL: confirmation of <leg> failed`, with no merged verdict.
  - The run-failure report lists the unfixed `[Harness]` item, its failure reason and its log path.
  - No verdict file holds a finding for it.

- If the item lifecycle fails, keep the merged verdict file, mark it `review FAIL` and release every lock the run holds.
  - No fix step addresses that file.
  - The TaskList still holds every item, including one whose fix the run already committed and whose done entry sits in the kept file.
  - The next run records that already-fixed item as `SKIPPED (already fixed)`.
