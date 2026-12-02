---
name: metrics-review
description: "Review a branch's code metrics, static performance and change coupling. Use /metrics-review, 'review the metrics', or as the metrics leg of /quality-gate."
---

# Metrics Review

Measure the branch against its base, inspect changed paths for performance regressions, and report historical change coupling. The skill writes reports only. Selected fixes go through [address-verdicts](../address-verdicts/SKILL.md).

## Usage

`/metrics-review [--base-ref <ref>] [--source-only]`

A standalone run creates a scratch run directory and resolves the base with `resolve-base-ref.sh` when omitted. If detection fails, report the failure with its stderr. Outside Git, measure session-edited files and mark Git-only checks unavailable.

A caller supplies the absolute run directory, repository, base, reviewed SHA, prepared diff and execution policy. Use the supplied snapshot. Standalone full measurement uses the session ID for its tool map.

## 1. Prepare inputs in the coordinator

Quality-gate calls this step before dispatching review workers. Standalone use does the same preparation before dispatching its judge. Follow [measurement preparation](references/metrics-leg.md).

- For a local quality gate, measure size and function structure with `--source-only`. [Proof review](../proof-review/SKILL.md) owns repository check execution. Carry omitted measurements into the report.
- Use `--source-only` for PRs and standalone runs that need size, function structure and Git churn without project execution.

- Use pinned coverage receipts when the PR adapter supplies them. Trusted standalone runs without the flag use full measurement.
- Run [change coupling](references/metrics-leg.md#change-coupling) once for the pinned range. Save its exit status and output with the prepared inputs.

## 2. Judge the prepared inputs

For a standalone run dispatch a fresh `reviewer`. Quality-gate dispatches this role in its shared fan-out.

Give the worker [the metrics lens](references/metrics-lens.md), the prepared report or availability reason, the diff, and the coupling result. The worker repeats no measurement, tool inspection, or history scan.

## 3. Verify and return

Check that the verdict and judge files exist and are usable. Where measurements ran, main runs `check-metrics-judge-coverage.py` against the numeric report and judge file. If the judge output is unusable, retry the judgment once against the same inputs. Surface a second failure as `metrics: FAIL - leg failed (<reason>)`. See [output checks](references/metrics-leg.md#4-a-failed-leg).

Report the verdict paths, findings by severity, tooling and setup outcomes, measurement availability, and coupling status. Coupling signals are advisory and stay outside the apply list.

Standalone runs finish with `<!-- claude-done: metrics-review[ scope=<base>..<head>] -->`, adding the scope when known. A quality-gate leg returns its files to the caller.

## Flowchart (human-facing)

The [flowchart](assets/flowchart.md) is for human review. The numbered workflow is authoritative.
