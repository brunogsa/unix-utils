---
name: metrics-review
description: "Review a branch's code metrics, static performance and change coupling. Use /metrics-review, 'review the metrics', or as the metrics leg of /quality-gate."
---

# Metrics Review

Measure the branch against its base, inspect changed paths for performance regressions, and report which files have often changed together in the past.

Use [reviewer standards](../reviewer-standards/SKILL.md) to assess measured regressions and prior findings.

The skill writes reports only. Selected fixes go through [address-verdicts](../address-verdicts/SKILL.md).

## Usage

`/metrics-review [--base-ref <ref>] [--source-only]`

For standalone review, create a scratch directory. If the user omitted the base, resolve it with `resolve-base-ref.py`. Report any detection failure with stderr.

Outside Git, measure the files edited during this session and mark Git-only checks unavailable.

A caller supplies the absolute run directory, repository, base, reviewed SHA, prepared diff and execution policy. Use that snapshot.

For a standalone full measurement, use the session ID to identify the list of available tools.

## Prepare a full PR file count

Use the supplied merge base and reviewed SHA. For a standalone review, run `git merge-base` on the chosen base ref and the exact head commit under review.

Count the complete committed diff even on re-review or when source metrics are unavailable.

Git counts a detected rename as one file. Include all changed files, including tests, fixtures, documentation, and code that connects components.

```sh
LC_ALL=C git diff --find-renames --shortstat <merge-base> <reviewed-sha> --
```

Return the number of changed files and the exact commit range. Empty output on success means zero. This operation writes no files.

If the command fails or there is no Git range, report why the count is unavailable.

| Changed files | Size |
| --- | --- |
| 1 to 7 | Small |
| 8 to 16 | Medium |
| 17 to 32 | Large |
| 33 or more | Review for a split |

Limit findings to the PR's changed files and lines. Apply whole-file metrics only to changed files.

Use [task-standards](../task-standards/SKILL.md) to assess whether a required refactor needs a separate PR. Report the file and line counts with the recommendation. [Implement](../implement/SKILL.md) handles the split.

## 1. Prepare inputs in the coordinator

Collect the full PR file count before measuring source. If the PR exceeds the 32-file guideline, give the reviewer the complete patch for that range. Reuse it if already prepared.

On a repeat review, limit inline findings to the patch showing changes since the last review.

Call [measure-code-changes](../../internal-skills/measure-code-changes/SKILL.md) in report-only mode with the exact commit range, execution policy, any decision and ranking from the gate, and any prior report or coverage receipts.

If the command exits with 2 because the gate input is invalid, fail the gate immediately. Any other exit 2 fails the measurement. Preserve static and coupling results.

After a repair, pass the private report from the same gate with the current decision and ranking. Check `incremental_metrics` for the origin of each measurement.

Local quality gates and PRs use source-only measurement. Give the reviewer the measurements, command failures, and change coupling results.

## 2. Judge the prepared inputs

For a standalone run, dispatch a fresh `reviewer`. Quality-gate dispatches this role alongside its other reviewers.

Give the worker [the metrics lens](references/metrics-lens.md), the prepared report or reason it is unavailable, the diff, the inputs for counting PR files, and the coupling result.

The worker must never repeat measurements, inspect tools again, or rescan history.

## 3. Verify and return

As coordinator, verify that the verdict and judge files exist and are usable. If measurements ran, run `check-metrics-judge-coverage.py` against the numeric report and judge file.

If either file is unusable or coverage fails, retry the review once with the same inputs and repeat verification. This counts as the quality gate's retry. If verification fails again, record `metrics: FAIL - leg failed (<reason>)`.

After verification and any retry, use the final verified local verdict. If neither attempt passed, write a separate local failure report in the run directory with the failure status and reason. Keep the leg failed and use this report only as evidence.

In either report, add or replace the [local check results](../../formats/review-report.md#local-check-results) immediately before `## Findings`. Add that heading if absent. Preserve finding numbers and leave the numeric report, judge and tooling files untouched.

Reconcile the table with the expected checks and raw outcomes, even when measurement or review fails. Cite each result once or explain the gap. Verify the saved table against those inputs and apply [reviewer standards](../reviewer-standards/SKILL.md) before deciding approval.

In PR mode, require the report to list every unavailable measurement. If the metrics review fails, merge the other reviews with k = 0.

Report the verdict paths, findings by severity, tooling and setup outcomes, measurement availability, full PR file count or its unavailability reason, and coupling status.

Treat change coupling as advice. Never include it in the list of fixes to apply.

Keep raw measurements as unnumbered evidence. Only add findings the reviewer confirmed to the list of fixes. Number tooling problems first and metrics findings after them.

When quality-gate requests this review, return the final rendered report path, check inventory, raw evidence and leg status after verifying the table.

## Flowchart (human-facing)

The [flowchart](assets/flowchart.md) is for human review. The numbered workflow is authoritative.
