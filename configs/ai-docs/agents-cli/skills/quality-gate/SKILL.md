---
name: quality-gate
description: "Review a branch in parallel using shared proof and independent review skills, writing missing planned tests and optionally applying other fixes. Triggers: /quality-gate, 'run the quality gate', 'full review pass', batch-end."
cap-developer-minutes: 124
cap-developer-minutes-runs: 7
cap-harness-minutes: 2488
cap-harness-minutes-runs: 7
---

# Quality Gate

Review the branch in parallel. §3 specifies each leg and its scope. §4.1 merges findings into `verdict_quality-gate_<branch>_<ts>.md` in CWD, metrics first.

Time each §3 leg, §4.1, §4.2 and each §6 apply dispatch using `scripts/quality-gate-clock.py mark <RUN_DIR> <phase> start|end`. Use distinct labels (e.g. `3-refactor`, `6-apply-1`) and pair each end with its start or it exits 2.

The §3 span targets 30 minutes. Finish every leg regardless. Judge, apply and total fall outside that target. §7 reports the clock without a phase mark.

## Render a review stamp

For `/quality-gate render-review-stamp <body-file> [--reviewed <full SHA>]`, run `python3 scripts/pr-review-stamp.py render <body-file>` with the optional reviewed SHA and return stdout. This operation reads the local body and performs no review or GitHub write.

## Usage

```
/quality-gate [--spec <path|none>] [--plan <path|none>] [--tasks <ids>]
              [--base-ref <ref>] [--intent-dir <dir>] [--review-guide <path>] [--runs <n>]
              [--risk-tier-file <path>] [--auto] [--report-only]
```

- `--spec` and `--plan` are optional. Pass `none` to skip discovery for that kind. Positional `spec_` and `plan_` paths work in either order.

- `--tasks <ids>` - comma-list of plan task ids (`1,2,5`) for the `compare-plan-and-tests` leg.
  - Omitted, §3 derives the ids from the plan's PR entry for the current branch.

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

Validate the arguments and require a Git worktree with a committed HEAD. Use `--base-ref` if given. Otherwise run `~/unix-utils/configs/ai-docs/agents-cli/scripts/resolve-base-ref.py`.

Verify that the base resolves to a commit with a common ancestor with HEAD. Stop on failure before asking questions or dispatching review legs. Use the [base error messages](references/resolve-spec-plan-base.md#base-ref).

## 2. Resolve documents and choose a fix policy

Use at most one spec and one plan. For each kind without an explicit selection, look only at top-level `spec_*.md` or `plan_*.md` files in the current directory. Use a sole match. Zero matches leave that kind absent.

Use the fix policy selected by the flags. If neither flag was passed, ask how to handle the review findings.

- **Auto-solve** (recommended default) - a fresh judge triages eligible findings, main marks the verdict, and `/address-verdicts` handles those marks.

- **Report only** - only missing planned tests apply; the human decides the rest, by hand or by tagging headings `[AI!]` for `/address-verdicts`.

If either kind has multiple matches, ask which one to use. Bundle both document choices and the fix-policy question into one prompt when they are open together. With `--auto`, stop on ambiguity and list the choices and flags. Follow [Spec and plan](references/resolve-spec-plan-base.md#spec-and-plan) for selection errors.

Print the selected paths and name any absent kind. A missing plan skips `compare-plan-and-tests`.

## 3. Prepare shared inputs, then dispatch the legs

Mint `<RUN_DIR>` in the session scratchpad. Record the full reviewed commit per [reviewed commit and stamp](references/reviewed-commit-and-stamp.md). Its parent session ID is the directory name above `scratchpad`.

Collect [intent](references/intent-sources.md) once. Retry each failed fetch once and carry any Important context finding into the verdict. Resolve the [re-review scope](references/re-review.md) before preparing the code legs. With no code legs, continue to §4.1 with any new intent finding.

Finish [shared preparation](references/prepare-and-dispatch.md#prepare-once) before dispatching any reviewer. It pins the comparison, prepares the proof, snapshots Scouts and scopes planned tests. A PR adapter supplies pinned CI evidence and the pre-review guide.

Dispatch the [applicable skills](references/prepare-and-dispatch.md#dispatch-the-reviews) as independent, report-only workers with unique output paths. Apply the headroom gate first. Each worker performs the assigned skill in its own context. Retries and repeated judgments use the same prepared inputs.

## 4. Collect the reports

Verify each declared output path exists and contains its expected verdict or explicit no-findings result. Collect the extra Scout, metrics, and proof artifacts listed in [preparation and dispatch](references/prepare-and-dispatch.md#collect-the-artifacts).

- **A leg's file is missing or empty** → re-dispatch once; still missing → flag it in the summary and let the other legs stand.

- A leg run that fails counts as one failed run; re-dispatch it once, alone, and record a lost run in `<RUN_DIR>/leg-failures.md`.
  - The retry rules, the no-finished-run finding and the `found by <m> of <N> runs` count: [`references/failed-runs-and-multi-run-merge.md`](references/failed-runs-and-multi-run-merge.md) "A failed leg run".

- **Never report from a leg's return message** - it truncates.

### 4.1. Merge the legs' files into one verdict

Skip this step only when there is no leg file, intent finding or failed leg to report. Otherwise follow [`references/merge-and-verify-verdict.md`](references/merge-and-verify-verdict.md) to merge, assemble, verify, then settle the scout tasks on Pass.

On Pass, [`references/item-lifecycle.md`](references/item-lifecycle.md) then drains the run's Scout, Side and Harness TaskList items into findings or `SKIPPED (<reason>)` lines; read it for the lock, offload and delete rules.

### 4.2. Triage the verdict in auto-solve

After a verified merge, follow [`references/fix-judge.md`](references/fix-judge.md) to select eligible headings and get marker proposals from one fresh judge reading the user-facing verdict. Main validates the whole proposal and edits only the headings.

Report-only, merge fallback and the colleague-PR caller skip triage.

## 5. Select required planned tests

Run `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-test-sdd-dispatch-list.py <verdict>` against the merged file, or the original `compare-plan-and-tests` verdict on merge fallback. Follow [Required planned tests](references/fix-judge.md#required-planned-tests) for automatic marks and explicit fallback selection. A /pr-review caller, regardless of author, or a colleague-PR caller applies nothing, including planned tests.

## 6. Apply through `/address-verdicts`

When selected findings exist, resolve the repo's test command and invoke in this session once:

- Auto-solve with verified triage (including an empty candidate list) uses `/address-verdicts --marked-in <merged> --auto --test-cmd <cmd>`.

- Report-only and fallback use explicit planned-test IDs pinned to their exact file, with `--auto --test-cmd <cmd>`.

  Pass `quality-gate required planned-test IDs: <ids>` with the same pinned IDs.

Pass `quality-gate-run-dir: <RUN_DIR>` for [final validation](references/shared-validation.md#final-commit). Use [the fix verification handoff](references/fix-review.md) for the outcome and publication checks.

### 6.2. List the fix commits as unreviewed and refresh the description

Require [final validation](references/shared-validation.md#final-commit) and a clear [publication gate](references/fix-review.md) before publishing.

Runs after §6 with a recorded `<REVIEWED>`, including when there was nothing to apply. The developer's own `--auto` on an auto-solve run confirms pushing the fix commits and writing the description. Follow [`references/unreviewed-commits-and-refresh.md`](references/unreviewed-commits-and-refresh.md).

## 7. Close with a report

**Open with the merged-or-closed warning when applicable, then the timing report. Otherwise open with timing**: mark the last open phase's `end` first, then paste the output of `scripts/quality-gate-clock.py report <RUN_DIR> --repo <repo name> --branch <branch>` verbatim. A non-zero exit reports `timing: not measured`, never an empty table, because a missing measurement must never read as a fast run.

Point the user to `scripts/quality-gate-clock.py history` for cross-run timings.

Then read [`references/final-report.md`](references/final-report.md) and report every item it lists: the verdict file paths, metrics results, findings by outcome, judge and fix-review status, the scout leg, and what `/address-verdicts` skipped or failed.

## 8. Done marker

After every other step, including applying fixes and §7's report, print this as the last line of your main-session output, alone on its own line:

`<!-- claude-done: quality-gate[ scope=<base>..<head>] -->`

Its scope, the print-nothing-after rule and the skill-name rule: [`references/final-report.md`](references/final-report.md) "Done marker rules".

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it: the steps above win; regenerate it when the flow changes.
