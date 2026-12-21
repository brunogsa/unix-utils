---
name: quality-gate
description: "Review a branch in parallel using shared proof and independent review skills, writing missing planned tests and optionally applying other fixes. Triggers: /quality-gate, 'run the quality gate', 'full review pass', batch-end."
cap-developer-minutes: 124
cap-developer-minutes-runs: 7
cap-harness-minutes: 2488
cap-harness-minutes-runs: 7
---

# Quality Gate

Review the branch in parallel. Each review is a leg. §3 defines each leg's scope. §4.1 merges findings into `verdict_quality-gate_<branch>_<ts>.md` in the current directory, with metrics first.

Time each §3 leg, §4.1, §4.2 and each dispatch to apply fixes in §6 using `scripts/quality-gate-clock.py mark <RUN_DIR> <phase> start|end`.
Use distinct labels such as `3-refactor` and `6-apply-1`. Pair each end with its start or the command exits 2.

Aim to complete §3 in 30 minutes. Finish every leg even if it takes longer. The target excludes time to judge or apply fixes and does not limit total runtime.

§7 reports timing without a phase mark.

## Render a review stamp

For `/quality-gate render-review-stamp <body-file> [--reviewed <full SHA>]`, run `python3 scripts/pr-review-stamp.py render <body-file>` with the optional reviewed SHA and return stdout.
This operation reads the local body without running a review or writing to GitHub.

## Usage

```
/quality-gate [--spec <path|none>] [--plan <path|none>] [--tasks <ids>]
              [--base-ref <ref>] [--intent-dir <dir>] [--review-guide <path>] [--runs <n>]
              [--risk-tier-file <path>] [--auto] [--report-only]
```

- `--spec` and `--plan` are optional. Pass `none` to skip discovery for that kind. Positional `spec_` and `plan_` paths work in either order.

- `--tasks <ids>` supplies comma-separated plan task IDs (`1,2,5`) for the `compare-plan-and-tests` leg.
  - If omitted, §3 derives the IDs from the plan's PR entry for the current branch.

- `--base-ref <ref>` overrides automatic Git base detection with a branch, tag, or commit SHA.

- Validate `--intent-dir`, `--review-guide`, `--runs`, `--risk-tier-file` and unknown flags against [Extra flags](references/run-count-and-flags.md#extra-flags).

- When `--review-guide` is supplied, pass the verified guide to every worker as context. Workers verify its claims against source and proof.

- `--auto` takes setup defaults and errors if a choice has none. It selects auto-solve unless combined with `--report-only`.

- `--report-only` applies only missing planned tests. Add `--auto` to skip prompts. When invoked by /pr-review, report all missing tests and apply none, for every author.

- Reject `--auto-solve` before any work with `--auto-solve is retired; use --auto`.

See [invocation examples](references/more-examples.md) for flag combinations.

## Run count by tier

Read the [risk tier and run count rules](references/run-count-and-flags.md#risk-tier). N defaults to 1 and changes only when the developer passes `--runs`. Shared preparation resolves or accepts the risk tier once in §3.

## 1. Validate arguments and resolve the review base

Validate the arguments and require a Git worktree with a committed HEAD. Use `--base-ref` if given. Otherwise run `~/unix-utils/configs/agents-cli/scripts/resolve-base-ref.py`.

Verify that the base resolves to a commit with a common ancestor with HEAD. Stop on failure before asking questions or dispatching review legs. Use the [base error messages](references/resolve-spec-plan-base.md#base-ref).

## 2. Resolve documents and choose a fix policy

Use at most one spec and one plan. For each kind without an explicit selection, search only the current directory's top level for `spec_*.md` or `plan_*.md`.
Use a sole match. If nothing matches, leave that kind absent.

Use the fix policy selected by the flags. If neither flag was passed, ask how to handle the review findings.

- **Auto-solve** is the recommended default. A judge with fresh context assesses eligible findings. The main agent marks the verdict, and `/address-verdicts` handles those marks.

- **Report only** applies only missing planned tests. The human decides the rest by hand or by tagging headings `[AI!]` for `/address-verdicts`.

If either kind has multiple matches, ask which to use. Bundle open document choices and the fix-policy question into one prompt.
With `--auto`, stop on ambiguity and list the choices and flags. Follow [Spec and plan](references/resolve-spec-plan-base.md#spec-and-plan) for selection errors.

Print the selected paths and name any absent kind. A missing plan skips `compare-plan-and-tests`.

## 3. Prepare shared inputs, then dispatch the legs

Create `<RUN_DIR>` in the session scratchpad. Record the full reviewed commit per [reviewed commit and stamp](references/reviewed-commit-and-stamp.md). The directory above `scratchpad` names the parent session ID.

Collect [intent](references/intent-sources.md) once. Retry each failed fetch once and include any Important context finding in the verdict.
Resolve the [re-review scope](references/re-review.md) before preparing the code legs. With no code legs, continue to §4.1 with any new intent finding.

Finish [shared preparation](references/prepare-and-dispatch.md#prepare-once) before dispatching any reviewer. It fixes the comparison range, prepares the proof, copies pending Scouts and selects which planned tests to review.

For PRs, the adapter supplies CI evidence for the exact revision and the pre-review guide.

Check that the machine has enough resources before dispatching the [applicable skills](references/prepare-and-dispatch.md#dispatch-the-reviews) as independent, report-only workers with unique output paths.
Each worker runs its assigned skill in its own context. Reuse the same prepared inputs for retries and repeated judgments.

## 4. Collect the reports

Verify each declared output path exists and contains its expected verdict or explicit no-findings result. Collect the extra Scout, metrics, and proof artifacts listed in [preparation and dispatch](references/prepare-and-dispatch.md#collect-the-artifacts).

- If **a leg's file is missing or empty**, re-dispatch once. If the file is still missing, flag it in the summary and keep the other legs' results.

- Count each failed leg run once. Re-dispatch it once on its own and record any lost run in `<RUN_DIR>/leg-failures.md`.
  - For retry rules, what to report if no run finishes and how to count `found by <m> of <N> runs`, see [`references/failed-runs-and-multi-run-merge.md`](references/failed-runs-and-multi-run-merge.md) under "A failed leg run".

- **Never report from a leg's return message** because it can be truncated.

### 4.1. Merge the legs' files into one verdict

Skip this step only when there is no leg file, intent finding or failed leg to report.
Otherwise follow [`references/merge-and-verify-verdict.md`](references/merge-and-verify-verdict.md) to merge, assemble, verify and then settle the Scout tasks on Pass.

On Pass, follow [`references/item-lifecycle.md`](references/item-lifecycle.md) for the lock, offload and deletion rules. Convert the run's Scout, Side and Harness TaskList items to findings or `SKIPPED (<reason>)` lines.

### 4.2. Triage the verdict in auto-solve

After verifying the merge, follow [`references/fix-judge.md`](references/fix-judge.md) to select eligible headings. Have one judge with fresh context read the user-facing verdict and propose markers.

The main agent validates the entire proposal and edits only the headings.

Skip triage in report-only mode, when the merge falls back or when the caller reviews a colleague's PR.

## 5. Select required planned tests

Run `~/unix-utils/configs/agents-cli/scripts/get-test-sdd-dispatch-list.py <verdict>` on the merged file. If the merge falls back, use the original `compare-plan-and-tests` verdict.
Follow [Required planned tests](references/fix-judge.md#required-planned-tests) for automatic marks and explicit fallback selection. Apply nothing, including planned tests, for colleague-PR callers or /pr-review callers regardless of PR author.

## 6. Apply through `/address-verdicts`

When selected findings exist, resolve the repo's test command and invoke `/address-verdicts` once in this session.

- Auto-solve with verified triage (including an empty candidate list) uses `/address-verdicts --marked-in <merged> --auto --test-cmd <cmd>`.

- Report-only and fallback use explicit planned-test IDs pinned to their exact file, with `--auto --test-cmd <cmd>`.

  Pass `quality-gate required planned-test IDs: <ids>` with the same pinned IDs.

Pass `quality-gate-run-dir: <RUN_DIR>` for [final validation](references/shared-validation.md#final-commit). Use [the fix verification handoff](references/fix-review.md) for the outcome and publication checks.

### 6.2. List the fix commits as unreviewed and refresh the description

Require [final validation](references/shared-validation.md#final-commit) and a clear [publication gate](references/fix-review.md) before publishing.

Run this step after §6 whenever you recorded `<REVIEWED>`, even if there was nothing to apply.
The developer's own `--auto` on an auto-solve run confirms pushing the fix commits and writing the description. Follow [`references/unreviewed-commits-and-refresh.md`](references/unreviewed-commits-and-refresh.md).

## 7. Close with a report

**Start with the merged-or-closed warning when applicable, then the timing report. Otherwise start with timing.**
Mark the last open phase's `end` first, then paste the output of `scripts/quality-gate-clock.py report <RUN_DIR> --repo <repo name> --branch <branch>` verbatim.
On a nonzero exit, report `timing: not measured`. An empty table could make a missing measurement look like a fast run.

Point the user to `scripts/quality-gate-clock.py history` for cross-run timings.

Then read [`references/final-report.md`](references/final-report.md) and report every item it lists.

Include verdict file paths, metrics results, findings by outcome, judge and fix-review status, the Scout leg and anything `/address-verdicts` skipped or failed.

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow for human readers. Use the steps above without loading the diagram. Regenerate it when the workflow changes.
