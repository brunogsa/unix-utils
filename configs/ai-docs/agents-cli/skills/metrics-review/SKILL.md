---
name: metrics-review
description: "Review a branch's code metrics, static performance and change coupling. Use /metrics-review, 'review the metrics', or as the metrics leg of /quality-gate."
---

# Metrics Review

Measure the branch against its base, inspect changed paths for performance regressions, and report historical change coupling. The skill writes reports only. Selected fixes go through [address-verdicts](../address-verdicts/SKILL.md).

## Usage

`/metrics-review [--base-ref <ref>] [--source-only]`

A standalone run creates a scratch run directory and resolves the base with `resolve-base-ref.py` when omitted. If detection fails, report the failure with its stderr. Outside Git, measure session-edited files and mark Git-only checks unavailable.

A caller supplies the absolute run directory, repository, base, reviewed SHA, prepared diff and execution policy. Use the supplied snapshot. Standalone full measurement uses the session ID for its tool map.

## 1. Prepare inputs in the coordinator

Call [measure-code-changes](../measure-code-changes/SKILL.md) with the pinned range, execution policy and any existing receipts. Local quality gates and PRs use source-only measurement. Return collector failures to the judge alongside available measurements and the coupling result.

## 2. Judge the prepared inputs

For a standalone run dispatch a fresh `reviewer`. Quality-gate dispatches this role in its shared fan-out.

Give the worker [the metrics lens](references/metrics-lens.md), the prepared report or availability reason, the diff, and the coupling result. The worker repeats no measurement, tool inspection, or history scan.

## 3. Verify and return

Check that the verdict and judge files exist and are usable. Where measurements ran, main runs `check-metrics-judge-coverage.py` against the numeric report and judge file.

If the judge output is unusable, retry the judgment once against the same inputs. Surface a second failure as `metrics: FAIL - leg failed (<reason>)`.

An exit 2 from measurement fails that measurement. Preserve static and coupling results.

For PR mode require the report to record every unavailable measurement. Merge other legs with k = 0 when this leg fails.

Report the verdict paths, findings by severity, tooling and setup outcomes, measurement availability, and coupling status. Coupling signals are advisory and stay outside the apply list.

Raw metric records stay as unnumbered evidence. Only judged findings enter the apply list. Number tooling problems first and metrics findings after them.

Standalone runs finish with `<!-- claude-done: metrics-review[ scope=<base>..<head>] -->`, adding the scope when known. A quality-gate leg returns its files to the caller.

## Flowchart (human-facing)

The [flowchart](assets/flowchart.md) is for human review. The numbered workflow is authoritative.
