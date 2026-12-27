---
name: quality-gate
description: "Review a branch in parallel using shared proof and independent review skills, writing missing planned tests and optionally applying other fixes. Triggers: /quality-gate, 'run the quality gate', 'full review pass', batch-end."
cap-developer-minutes: 124
cap-developer-minutes-runs: 7
cap-harness-minutes: 2488
cap-harness-minutes-runs: 7
---

# Quality Gate

§3 runs parallel reviews called legs. §4.1 writes `review_quality-gate_<branch>_<ts>.md` locally, metrics first.

Time each §3 leg, §4.1, §4.2 and each dispatch to apply fixes in §6 using `scripts/quality-gate-clock.py mark <RUN_DIR> <phase> start|end`.
Use distinct labels such as `3-refactor` and `6-apply-1`. Pair each end with its start or the command exits 2.

Target 30 minutes for §3. Finish all legs. Exclude triage and application. Leave §7 untimed.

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

- Validate `--intent-dir`, `--review-guide`, `--runs`, `--risk-tier-file` and unknown flags against [Extra flags](#extra-flags).

- When `--review-guide` is supplied, pass the verified guide to every worker as context. Workers verify its claims against source and proof.

- `--auto` uses setup defaults and fails if any are missing. It selects auto-solve unless paired with `--report-only`.

- Standalone `--report-only` adds only missing planned tests. For `/pr-review` or colleagues' PRs, report everything and forbid all fixes, including tests and tooling, regardless of flags.

  Enforce these limits before preparation, retries, fallback and handoff. Use the colleague restrictions for uncertain authorship. They override interactive selection.

- Reject `--auto-solve` before any work with `--auto-solve is retired; use --auto`.

## Review options and risk

### Extra flags

- `--intent-dir <dir>` reuses available intent and failed-source records from an earlier fetch, such as `/pr-review`'s `<work dir>/intent`. See [Intent sources](#intent-sources).
  - Fetching twice doubles tracker calls. The second fetch could fail even if the first succeeded.

- `--review-guide <path>` supplies a verified local copy of the posted pre-review comment. Require its full `Snapshot do PR` stamp to match `<REVIEWED>` before dispatch.

  Give every review worker and lens the path for context. Use the same risk file the caller specified.

- `--runs <n>` sets how often each repeating review leg runs. The default is 1.
  - Pass it only when the developer explicitly requests multiple runs. Never raise N based on tier.
  - `<n>` must be an integer from 1 to 3. Never adjust an out-of-range value to fit.
    - Anything else (`-1`, `0`, `4`, `2.5`, `two`) exits non-zero with an error naming the allowed range 1-3.

    - It does so before any leg starts.

  - With N 1 at every tier, the 1-3 range check is the only rejection.

- `--risk-tier-file <path>` supplies the file to read as described in "Risk tier".

- Any flag named in neither the main skill's Usage section nor this list exits non-zero with an error before any leg starts.
  - A flag the skill does not know is never dropped silently, since the developer would believe it took effect.

### Risk tier

Use the `rate-change-risk` skill as the tier source. Its "When to rate and re-rate" section defines `check`, `write` and re-rating.

Its "Missing or failed ratings" section defines the High default.

- Check the rating against the reviewed SHA, concern, and evidence basis. Reuse the pinned PR basis when supplied.
  - On exit 0 use the printed tier.

  - On any other exit, or with no flag, re-rate through `rate-change-risk` over the whole branch diff and store it with `write`.

  - A rating for a different commit or concern could set the wrong evidence requirements for this run.

- When the re-rating fails or returns nothing for 30 minutes, count the tier as High and say why in the verdict.

- Add the line `Tier: <Low|Medium|High>` to `stamp.md`, the tier used for `<REVIEWED>`, and use it in the §6.2 refresh when the published head matches. Never invent a tier here.

- Add `Runs: <N>` to `stamp.md` immediately after the tier line. Use the count the repeating legs ran.
  - Readers need N to interpret `found by <m> of <N> runs`.

### Concern text

Follow the `rate-change-risk` skill's "Concern text" rules for trimming concern text and deciding when to treat it as absent.

- Pass the trimmed concern text to every leg in the prepared inputs.
  - Each first-round leg reviews the whole diff, starting with its focus. Follow [repair scope](references/re-review.md) on subsequent rounds.

- With no concern text, omit `Focus` for every leg.
  - A reviewer might mistake a blank focus for a concern to investigate.

- When the prepared changed-path list has no match for the focus, add the line `Concern: no changed file matched` to `stamp.md`.
  - Reviewers still received the focus. It can affect what they check first even when no file matches.

### Run count by tier

The [dispatch table](references/prepare-and-dispatch.md#dispatch-the-reviews) identifies which skills run N times. N defaults to 1 at every tier. Only `--runs <n>` changes it. Repeat the judgment and reuse the prepared proof and context.

Pass the risk tier to [proof-review](../proof-review/SKILL.md) for required evidence and [pr-proof-section](../pr-proof-section/SKILL.md) for the PR guide's file and line limits.

- For a branch without a PR, write the findings in the verdict without a read list. This omission is neither a failure nor a finding.
  - The read list belongs to the shared PR evidence renderer.

## 1. Validate arguments and resolve the review base

Validate the arguments and require a Git worktree with a committed HEAD. Use `--base-ref` if given. Otherwise run `~/unix-utils/configs/agents-cli/scripts/resolve-base-ref.py`.

Verify that the base resolves to a commit with a common ancestor with HEAD. Stop on failure before asking questions or dispatching review legs. Use the [base error messages](references/resolve-spec-plan-base.md#base-ref).

## 2. Resolve documents and choose a fix policy

Use at most one spec and one plan. For each kind without an explicit selection, search only the current directory's top level for `spec_*.md` or `plan_*.md`.
Use a sole match. If nothing matches, leave that kind absent.

Use the fix policy selected by the flags. If neither flag was passed, ask how to handle the review findings.

- **Auto-solve** selects fixes after independent confirmation.

- **Report only** leaves other findings for human selection.

If either kind has multiple matches, ask which to use. Bundle open document choices and the fix-policy question into one prompt.
With `--auto`, stop on ambiguity and list the choices and flags. Follow [Spec and plan](references/resolve-spec-plan-base.md#spec-and-plan) for selection errors.

Print the selected paths and name any absent kind. A missing plan skips `compare-plan-and-tests`.

## 3. Prepare shared inputs, then dispatch the legs

Create `<RUN_DIR>` in the session scratchpad. Its parent’s parent names the session.

Follow [shared dispatch](../dispatch-and-verify-agents/SKILL.md) and [reviewer standards](../reviewer-standards/SKILL.md). Keep [review history](../../formats/review-history.md) in `<RUN_DIR>/review.json` across handoffs. Use `automatic` for authorized repairs including standalone planned tests. Use `single` for one-off reports and read-only PRs.

Before discovery, pin all required legs, checks, criteria and base. Validate against independent inputs and measured revision. Include parallel repeats, confirmation and approvals in one round.

### Record the reviewed commit

Record the full SHA with `REVIEWED=$(git rev-parse HEAD)` before any leg or fix can move HEAD. §4.1 stamps it and §6.2 reads it.
- Every §6 fix commit moves HEAD. Reading the SHA later could stamp a commit the legs never reviewed.

### Intent sources

Collect intent once. Retry each failed fetch once and include any Important context finding in the verdict.

#### 1. Read every intent source the PR has

Read the spec, plan entry for this PR, PR title, description's `## Context` section, linked ticket and PR's place in its stack. Read them again on each re-review.

- Skip any spec or plan that §2 could not resolve. Read the remaining sources.
  - A quick fix with neither still reads its title, description and ticket, and writes its verdict.

- If the PR names no ticket, skip that source and continue.

- With `--intent-dir <dir>`, read the saved `.md` sources, `failed-sources.json`, and `broken-refs.md` from that directory. The latter two record gaps. Reuse the completed fetch so every leg sees the same inputs.

- Without it, use the shared [intent fetch](../collect-review-intent/SKILL.md) under `<RUN_DIR>`. Build its manifest from the available PR text, parent PR text and cited tickets.

- Retry each failed attempt to read optional PR text or discover references once. If the retry fails, save the source's role, reference, and diagnostic.

- With no open PR, read the available local spec and plan. Optional sources with no document or reference are simply absent.

The fetcher retries tracker errors once and retains successful reads. Continue reviewing after a failed fetch or absent intent.

If a linked ticket returns a not-found response while authenticated, still report a broken reference.

#### 2. Record missing or unavailable intent

Write one `[Important][auto-review][Intent]` finding in `<RUN_DIR>/intent-context.md` if any expected source remains unavailable after retry or no readable source explains the need and completion criteria.

- Use the heading `### 1. 🔴 [Important][auto-review][Intent] Review intent incomplete` and the standard finding body. The scope is the change as a whole.

- Name each unavailable source, its failure reason and what intent could not be checked.

- When no source explains the change, ask why it is needed and how to tell when it is complete. Include confirmed broken references in the supporting context.

- Include any intent preparation or read errors when the verdict can still be written. A colleague review still requires the exact PR head and base.

- Have the main agent write this finding once and include it in the merged verdict. For teammate PRs, `/pr-review` posts it using its [context anchor and duplicate rules](../pr-review/SKILL.md).

- For standalone runs, also bring confirmed broken-reference entries into `intent-context.md`, with numbered headings tagged `[Recommended][auto-review][Intent]` and standard finding bodies. Colleague review posts those entries separately.

The diff and available sources can support a review, but the reviewer cannot verify whether the change satisfies missing intent.

#### 3. Give the legs the intent

Give the review legs the prepared intent and selected document paths. Reuse these inputs when a worker retries.

#### 4. Plan and PR rules for correctness-review

Give [correctness-review](../correctness-review/SKILL.md) these rules when reviewing a PR and use its usual routing and source tags.

- **Plan drift**. Raise separate findings for work outside the plan entry's deliverable and for missing revert steps the plan entry requires in the PR description.

- **Branch with no plan entry**. Review it as a plan-less PR.

- **Self-contained**. If a PR needs a later PR to be usable, raise a finding unless its plan entry names an accepted exception.
  - One exception is a PR that only defines a contract so each team can develop against mocks.

  - If the PR does not fit the named exception, explain why in a finding. For example, a contract PR might also ship a feature.

- **Plan-less PR**. Apply these rules if there is no plan or the entry has no revert or flag fields.
  - Raise a finding asking whether the PR is self-contained.

  - Raise a revert finding only if the revert steps create-pr derived from the diff are missing or inconsistent with it, or if create-pr cannot derive them.

  - A missing field in the plan is never plan drift.

  - Only for Medium or High risk, raise a finding asking whether to ship behind a flag or start with a smaller change.

The plan-less rules judge the diff so that missing fields in older plans never count as defects.

### Determine review scope

The stamp is a `Reviewed commit: <sha>` line.

For an open PR, read the description's completion stamp with `python3 scripts/pr-review-stamp.py read <body-file>` before the legs start. Accept only 40 lowercase hex characters. Treat other values as missing.

- **Your own branch with an open PR.** Run `python3 scripts/pr-review-stamp.py read <body-file>` on the PR description. It reads the hidden completion marker, with the legacy section as fallback.

  Fall back to the newest complete verdict for the branch in CWD if there is no stamp or open PR.

- **A colleague's PR.** [PR review's checkpoint discovery](../pr-review/SKILL.md) restores a complete verdict from a previous run for the same repository and PR.

  If the remote review includes a completion marker, it can supply a signed stamp identifying the reviewer. If no complete verdict matches the remote stamp, follow the [missing-verdict rule](references/re-review.md).

  Suppress duplicate comments for posted findings.

Require both the stamp and a final `## Unreviewed commits` section to exclude interrupted runs.

Use a complete `Review scope: intent only` verdict for the range and intent fingerprint.

Read the latest earlier complete code verdict for code findings and receipts.

PR review restores both files when available.

Resume [pending work and repairs](references/re-review.md) before stamp shortcuts. Without a stamp, review fully.

With a stamp, [classify it and choose the review range](references/re-review.md). With no code legs, continue to §4.1 with any new intent finding.

### Prepare the code reviews

Finish [shared preparation](references/prepare-and-dispatch.md#prepare-once) before dispatching any reviewer. It fixes the comparison range, prepares the proof, copies pending Scouts and selects which planned tests to review.

For PRs, the adapter supplies CI evidence for the exact revision and the pre-review guide.

After checking headroom, dispatch [independent report-only legs](references/prepare-and-dispatch.md#dispatch-the-reviews) with distinct paths. Reuse prepared inputs on retries.

## 4. Collect the reports

Verify each declared output path exists and contains its expected verdict or explicit no-findings result. Collect the extra Scout, metrics, and proof artifacts listed in [preparation and dispatch](references/prepare-and-dispatch.md#collect-the-artifacts).

- If **a leg's file is missing or empty**, re-dispatch once. If the file is still missing, flag it in the summary and keep the other legs' results.

- Count each failed leg run once. Re-dispatch it once on its own and record any lost run in `<RUN_DIR>/leg-failures.md`.
  - For retry rules, what to report if no run finishes and how to count `found by <m> of <N> runs`, see [`references/failed-runs-and-multi-run-merge.md`](references/failed-runs-and-multi-run-merge.md) under "A failed leg run".

- **Never report from worker messages.** Retain partial reports. Hold missing mandatory legs, approvals or checks even if the merge succeeds.

### 4.1. Merge the legs' files into one verdict

If [re-review](references/re-review.md#3-the-new-diff) finds only base merges without new intent findings or outstanding work, verify coverage and approvals before advancing the [intent-only stamp](references/merge-and-verify-verdict.md#write-the-stamp-file).

Write empty `## Findings` and continue to §6.2 and §7.

For leg files, context findings or failures, [merge and verify](references/merge-and-verify-verdict.md). Require [confirmation](references/confirmation-pass.md) and replay the decision even on empty batches. Hold incomplete reviews before triage, edits or publication.

On Pass, follow [`references/item-lifecycle.md`](references/item-lifecycle.md) for the lock, offload and deletion rules. Convert the run's Scout, Side and Harness TaskList items to findings or `SKIPPED (<reason>)` lines.

### 4.2. Triage the verdict in auto-solve

For authorized local auto-solve, validate [fix proposals](references/fix-judge.md) after verified merge and completed confirmation. Skip triage on fallback, colleague reviews and `/pr-review`.

## 5. Select required planned tests

Run `~/unix-utils/configs/agents-cli/scripts/get-test-sdd-dispatch-list.py <verdict>` on the merged file. If the merge falls back, use the original `compare-plan-and-tests` verdict.

Follow [Required planned tests](references/fix-judge.md#required-planned-tests) for automatic marks and fallback. Report every finding before filtering IDs. Retain the original edit policy across handoffs.

## 6. Apply through `/address-verdicts`

Require `fail` with `can_review`. Match every selected ID to a confirmed blocker with action `repair`. Enforce caller permissions and [challenge or recovery](../dispatch-and-verify-agents/SKILL.md). Resolve the test command and call `/address-verdicts` in-session for authorized selections.

- Auto-solve with verified triage (including empty candidate lists) uses `/address-verdicts --marked-in <merged> --auto --test-cmd <cmd>`. Validate every mark against permitted IDs.

- Report-only and fallback use explicit planned-test IDs pinned to their exact file, with `--auto --test-cmd <cmd>`.

  Pass `quality-gate required planned-test IDs: <ids>` with the same pinned IDs.

Pass `quality-gate-run-dir: <RUN_DIR>` for [final validation](references/shared-validation.md#final-commit) and [fix verification](references/fix-review.md).

### 6.2. List the fix commits as unreviewed and refresh the description

After §6, complete every verdict with a recorded `<REVIEWED>`. Use [final validation](references/shared-validation.md#final-commit)'s SHA as `<FINAL_HEAD>`, or `<REVIEWED>` when nothing applied.

List `git log --format='%h %s' <REVIEWED>..<FINAL_HEAD>` or `none` if empty. Later commits still need review.

Check the current file ending and append `## Unreviewed commits` with that list last in one Edit or apply_patch operation.

Require [final validation](references/shared-validation.md#final-commit) and a clear [publication gate](references/fix-review.md) even without edits. Only direct developer runs with an open PR can [refresh descriptions](references/unreviewed-commits-and-refresh.md).

If publication stays pending, insert the reason before `## Unreviewed commits` so that section stays last. Warn about every unpushed fix in §7.

## 7. Close with a report

**Start with the merged-or-closed warning when applicable, then the timing report. Otherwise start with timing.**
Mark the last open phase's `end` first, then paste the output of `scripts/quality-gate-clock.py report <RUN_DIR> --repo <repo name> --branch <branch>` verbatim.
On a nonzero exit, report `timing: not measured`. An empty table could make a missing measurement look like a fast run.

Point the user to `scripts/quality-gate-clock.py history` for cross-run timings.

Use the apply ledger where available. Report the saved decision and reasons for every hold.

### Timing, files and measured results

- List every verdict path, including the merged file, the rendered metrics verdict and judge file in `<RUN_DIR>`, the source paths §4.1 moved and any fallback.
  - Name any leg that produced no file. Include `compare-plan-and-tests` if §2 found no plan.

- **A failed metrics leg reads `metrics: FAIL - leg failed (<reason>)`, never as clean.**

- **Each line of `<RUN_DIR>/leg-failures.md` reads `<leg> run <n>: FAIL (<reason>)`, never as clean.**
  - Without that file it reads `leg failures: none`.

- **A verdict file write that failed reads `verdict file: FAIL (write failed: <reason>)`, with the findings printed to stdout and the run's exit code non-zero, never as clean.**

- For each deferred tooling request, report `pessimistic, tooling deferred` or `not measured: no language entry` as a failing score. Never score either as neutral.

- List each `[metrics]` finding from the judge that received a fix, with its commit SHA. List each record still open, including rejected exceptions.

- Name the validation inventory and receipt directory. Count checks run and reused per commit. Link every failed or unavailable result.

- Report each file that ran and its estimated workload from `mutation_estimates`. Separate policy exemptions in `mutation_skip_reason` from budget skips in `mutants_not_run`.

  Budget skips are advisory and leave measurements incomplete. Include reasons, test times and mutant counts when available. Report survivors and tool failures separately.

- Name each deferred integration suite with its final commit, outcome and receipt. Report blocked publication with the missing or failing proof.

- Report `Publication gate: clear` or `Publication gate: held (<reason>)`, with each failing finding or proof linked and the final local SHA when available.

- Use the apply ledger to report time spent applying fixes, TDD batches, units and observed RED and GREEN rounds. Mark missing measurements as unavailable.

- Count the judge's dismissed records and link its file. If absent, print `dismissed: not counted (no judge file)`.

- Report the full PR file count or explain why it is unavailable, even on re-review. Report local source metrics and omissions.

  For colleagues' PRs, report static performance and coupling, and mark numeric measurement unavailable.

### Findings

- **Give each finding a one-line recap and its `quality-gate#N [<lens>] (<file>:<lines>)` reference, or `<lens>#N (...)` on fallback. Never give only an ID, count or SHA.**

- Give the commit SHA for each applied finding.

- Count applied, skipped, invalid and unresolved findings per severity. Link the triage judge's reasons for exceeding a soft target.

- On report-only runs, list findings outside planned tests under `Not judged` for fix selection. Include confirmation outcomes, unresolved IDs and reasons in every mode.

  To act on them, mark `[AI!]` and run `/address-verdicts`, or re-run `/quality-gate --auto`.

- If selection succeeds with no candidates, report `judge: not run (no eligible findings)`. For failure or fallback, report `judge: FAIL (<reason>)` or `judge: not run (merge fell back)` as applicable.

- Report the apply ledger's `Fix verification` status and original or corrective SHAs with their evidence. If nothing landed, report `fix verification: not applicable`.

- List the tests in the `compare-plan-and-tests` finding `Unplanned tests added by the branch`. Never dispatch it. Only the human can mark it `[Done]`.

- Explain each `/address-verdicts` skip and what each failed fix needs for a retry.

- Give the reason and evidence for each finding ruled invalid.

- If the review raised an Important intent finding, include it with the unavailable sources and errors or the missing statement of intent.

- Report the §6.2 description refresh using the applicable outcome below.
  - `pushed <old SHA>..<new SHA> to <branch>; description written (completed review: <REVIEWED>)`, after publication succeeds.

  - `description refresh: pending (<reason>)` if held with no local-only fix commits. Name the reason, including when an unattended report-only run leaves it pending.

  - `WARNING: <n> fix commits exist only on the local branch; merging the PR now ships without them (<reason>)`.
    - Reasons include a skill caller's run, an unattended report-only run, a declined prompt, a failed push, or an absent PR.

  - `WARNING: PR #<pr> merged (or closed) at <sha> without these <n> fix commits, which exist only on the local branch; offer: a follow-up PR from the base branch`.
    - It is §7's first line, used when §6.2's re-read finds the PR merged or closed.

  - The developer uses this report to decide whether to merge. A neutral "pending" can hide fixes missing from the PR.

  - The developer's own `--auto` on an auto-solve run authorizes publication, so this line records what reached the PR.

- State that unannotated findings remain untouched. A later `/address-verdicts` run handles any you tag `[AI!]`.

### Scout leg

Report the run outcome and each nonempty group of IDs. Read IDs from `<RUN_DIR>/scout-outcomes.md` each time.

- Use the applicable run outcome below.
  - `scout leg: not run (no pending scout)`.
  - `scout leg: not run (no tasklist for session <SESSION_ID>)`.
  - `scout leg: FAIL (export exited <rc>: <stderr>)`, a failing outcome, never a clean one.
  - `scout leg: merge fell back, no scout task deleted`.
  - `compare-plan-and-tests: every plan task (no PR entry names <branch>)`.
  - `compare-plan-and-tests leg: FAIL (task scoping exited <rc>: <stderr>)`, a failing outcome, never a clean one.

- After a successful merge, report each nonempty group below.
  - List deleted in-goal IDs with the merged verdict path where their findings appear.
  - List in-goal IDs completed as already fixed, with their evidence. Never report them as dropped by the merge.
  - List IDs kept because the merge dropped them or they failed the ID check. Give each reason.
  - For off-goal items left in the tasklist for the human, list only IDs. Omit the finding text.

- List TaskList IDs for new Scouts from triage, application, fix review or correction. Keep the details in the TaskList.

## Tools and background

The [phase clock](scripts/quality-gate-clock.py) records timings. The [stamp tool](scripts/pr-review-stamp.py) reads and renders PR checkpoints. See the [tests](scripts/tests/) when maintaining these tools.

For background on the design, see [phase timing](references/phase-timing-rationale.md) and [review dispatch and fixes](references/dispatch-and-apply-rationale.md).

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow for human readers. Use the steps above without loading the diagram. Regenerate it when the workflow changes.
