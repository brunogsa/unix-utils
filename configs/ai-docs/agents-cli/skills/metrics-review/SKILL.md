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

## Agreed mutation policy (pending runner implementation)

The target policy limits mutation latency and concentrates it on plausible delivery failures. The collector still uses a flat 300-second default and has no LLM file-ranking input. This design requires runner changes before it can govern execution.

- Run mutation only within a trusted quality-gate metrics leg. Standalone reviews and Low-risk changes omit it by policy.

- Use one shared deadline including forecasts and mutation execution, 240 seconds for Medium and 480 seconds for High.

- Reuse the gate's pinned full-diff LLM assessment from [rate-change-risk](../rate-change-risk/SKILL.md), respecting repository risk rules. Metrics review performs no new risk assessment.

- Require the gate to obtain missing valid risk or ranking inputs before mutation, or return a gate error. Ranking is required only when eligible candidates exist.

- Rank eligible changed source paths across languages by LLM judgment of plausible failure and consequence. Use verified coverage, CRAP, relative churn and test scope. Favor unique E2E evidence of consequential interactions.

- Prefer cheaper files among equally consequential candidates.

- Let the runner try the next ranked file that fits the remaining deadline, so estimation errors need not waste the budget.

- Report policy omissions separately from advisory budget skips, execution failures and surviving mutants. Each outcome has a different implication for review completeness.

## Prepare a full PR file count

Use the pinned merge base and reviewed SHA. For a standalone review, resolve
the merge base of the chosen base ref and pinned head with `git merge-base`.
Count the complete committed diff even on re-review or when source metrics
are unavailable. Git counts a detected rename as one file. All changed files
count, including tests, fixtures, docs, and wiring.

```sh
LC_ALL=C git diff --find-renames --shortstat <merge-base> <reviewed-sha> --
```

Return the changed-file total and pinned range. Empty output on success means
zero. Return an unavailability reason if the command fails or there is no
Git range. This operation writes no files.

| Changed files | Size |
| --- | --- |
| 1 to 7 | Small |
| 8 to 16 | Medium |
| 17 to 32 | Large |
| 33 or more | Review for a split |

Findings target the PR's changed files and changed lines; whole-file metrics apply only to changed files.

- A forced refactor above 2 files or 64 lines is split out before any PR opens, as branch `<pr>a` (refactor) then `<pr>b`.
  - [Example] `implement`'s forced-refactor-split reference holds the rule.
  - [Why] Refactors land before behavior changes so each diff reviews one kind of change, and no open PR has to be closed.

## 1. Prepare inputs in the coordinator

Collect the full PR file count before measuring source. Above the 32-file soft
limit, supply the full pinned patch for size judgment. Reuse it if prepared.
On re-review retain the incremental patch as the scope for inline findings.

Call [measure-code-changes](../measure-code-changes/SKILL.md) with the pinned range, execution policy and any existing receipts. Local quality gates and PRs use source-only measurement. Return collector failures to the judge alongside available measurements and the coupling result.

## 2. Judge the prepared inputs

For a standalone run dispatch a fresh `reviewer`. Quality-gate dispatches this role in its shared fan-out.

Give the worker [the metrics lens](references/metrics-lens.md), the prepared report or availability reason, the diff, the PR file-count inputs, and the coupling result. The worker repeats no measurement, tool inspection, or history scan.

## 3. Verify and return

Check that the verdict and judge files exist and are usable. Where measurements ran, main runs `check-metrics-judge-coverage.py` against the numeric report and judge file.

If the judge output is unusable, retry the judgment once against the same inputs. Surface a second failure as `metrics: FAIL - leg failed (<reason>)`.

An exit 2 from measurement fails that measurement. Preserve static and coupling results.

For PR mode require the report to record every unavailable measurement. Merge other legs with k = 0 when this leg fails.

Report the verdict paths, findings by severity, tooling and setup outcomes, measurement availability, full PR file count or its unavailability reason, and coupling status. Coupling signals are advisory and stay outside the apply list.

Raw metric records stay as unnumbered evidence. Only judged findings enter the apply list. Number tooling problems first and metrics findings after them.

A quality-gate leg returns its files to the caller.

## Flowchart (human-facing)

The [flowchart](assets/flowchart.md) is for human review. The numbered workflow is authoritative.
