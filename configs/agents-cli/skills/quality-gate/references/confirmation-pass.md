# Confirm each leg's verdict file

In §4 follow [shared dispatch](../../dispatch-and-verify-agent/SKILL.md) and [reviewer standards](../../reviewer-standards/SKILL.md) in both clients. Include every dispatched leg, repeat and supplemental source. Verify [skipped coverage](re-review.md#repair-rounds) against the original evidence. Never synthesize a report or resubmit earlier findings.

## Run the confirmation

As each source arrives, save its path, leg, run, evidence and explicit empty outcome or finding IDs. Release each finished worker, including failed attempts. Reclaim the slot after confirmed release.

Continue collecting results during confirmation. Include findings from intent-only reviews and failed legs as soon as their evidence is ready.

Match source numbers to stable IDs by evidence. Save aliases, earlier rulings, repairs and counterevidence. Apply [shared dispatch](../../dispatch-and-verify-agent/SKILL.md) every round. Reuse an independent ruling once only for identical ID, claim, severity, round, reviewed SHA, criteria and evidence, including metrics.

Use [dispatch](../../../formats/review-history.md#dispatch) before forming each batch. Include only its outstanding `judge_ids`. Keep settled IDs, prior advisories and exclusions in history. Verify actual repairs separately.

Start each ready batch as headroom and slots allow. Queue excess work. Keep discovery and judgment independent. Keep the same pending round and pinned SHA throughout.

Send each nonempty batch of outstanding IDs to a fresh sibling `reviewer` in confirmation mode with the [report rubric](../../write-review-report/SKILL.md), pinned evidence and applicable instructions.

Include exact PR target, default branch and parent merge status for base claims. Record unknowns and whether readers would take the wrong action.

Require evidence, reasons and confidence from 0.0 to 1.0 per ID. Drop supported rejections and sub-80% claims with reasons. Never turn them into questions. Hold unsupported or conflicting rulings.

On focused follow-up, require independent confirmation of Important severity and an eligible [repair finding](../../reviewer-standards/SKILL.md) before admitting a new finding. Exclude all others from merge and selection.

Use chunks of 32 findings, or 20 without measurements. Track each assignment separately. Record a valid empty batch without dispatching a judge. Require checks and approvals even then.

## Reconcile before merging

Wait for every run, retry, supplemental source and confirmation. Reconcile aliases across legs with the original IDs. Send disputed matches, claims, severity and changed evidence for independent resolution within the retry rules. Never vote by run count.

Require one supported ruling per outstanding ID and all assigned confirmation results, including specialist dispositions. Recheck coverage against pinned assignments and measured revision. Hold confirmation gaps or unresolved conflicts before deduplication, merge, triage or edits.

Keep discovery failures in the [failure report](failed-runs-and-multi-run-merge.md). A failed leg cannot supply an empty result or clear a required check.

## Record round yield

The coordinator saves `<RUN_DIR>/review-yield.json` as a JSON array. Update one row per history index on completion or resume. Reconcile against saved history and measured wall time. Preserve review limits and decisions.

```json
[{"round":1,"revision":"<SHA>","confirmed":2,"rejected":1,"regressions":1,"resolutions":0,"elapsed_seconds":null}]
```

Count each original ID once across aliases, repeats, retries and resumes. Use first independent rulings for confirmed and rejected totals. Count newly confirmed repair regressions within confirmed and independently evidenced closures within resolutions. Exclude duplicate rulings and carried findings.

Use integer counts and the pinned revision. Measure elapsed seconds from round start through decision, counting overlapping work once. Use JSON null when timing is unavailable.

## Count a confirmation as failed

Count any of the following as a failed confirmation. Merge nothing from a failed confirmation.

- Missing, extra, duplicate, stale, conflicting, unsupported or malformed rulings.

- A verdict with no confidence.

- A confidence outside 0.0 to 1.0, such as `65`.

- A stop at the turn cap.

- A run that produces no further output for 16 minutes.

## Retry and diagnose

Retry outstanding IDs once in this round. Retain valid chunks. Discard malformed chunks atomically. Require exact coverage, current approvals and checks before completion.

- If the first attempt hit the turn cap, split the findings in half for the retry so each gets a verdict.
  - If the file has only one finding, count the retry as failed without splitting and proceed to diagnosis.
  - Halve once only.

- A retry that never returns counts as a failed retry.

If the retry also fails, diagnose the failure before deciding how to proceed.

- If the diagnosis finds no defect, as with a network disconnect during a call, retry once more without filing a `[Harness]` item.
  - When that retry succeeds, the merge goes ahead with no `review FAIL` line.

- On a defect, file a `[Harness]` item per [harness fixes](harness-fixes.md). Retry once after an authorized correction. Revalidate changed inputs. Withhold fixes in PR, colleague and report-only runs. Otherwise report the blocker.

## When the fix and its retry fail

The `[Harness]` fix itself can fail, for example if tests still fail.

- If the final retry succeeds, raise an `[Important][Harness][scout]` finding in the verdict file. Include the failure reason and log path.
  - Exclude it from the Nit limit. Keep it diagnostic only.
  - Omit it from run-failure reports.

- If the final retry also fails, end the run as `review FAIL: confirmation of <leg> failed`, with no merged verdict.
  - The run-failure report lists the unfixed `[Harness]` item, its failure reason and its log path.
  - No verdict file holds a finding for it.

- If the item lifecycle fails, keep the merged verdict file, mark it `review FAIL` and release every lock the run holds.
  - Apply no fixes from that file.
  - Keep every item in the TaskList, even if the run committed its fix and recorded it as done in the retained verdict.
  - The next run records that already-fixed item as `SKIPPED (already fixed)`.
