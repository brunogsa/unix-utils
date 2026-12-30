---
name: quality-gate
description: "Review a branch in parallel using shared proof and independent review skills, writing missing planned tests and optionally applying other fixes. Triggers: /quality-gate, 'run the quality gate', 'full review pass', batch-end."
cap-developer-minutes: 124
cap-developer-minutes-runs: 7
cap-harness-minutes: 2488
cap-harness-minutes-runs: 7
---

# Quality Gate

For `/quality-gate shared-validation` load only [shared validation](references/shared-validation.md) and return its instructions without review or writes.

§3 runs parallel legs. §4.1 writes local `review_quality-gate_<branch>_<ts>.md` with metrics first.

Pair `scripts/quality-gate-clock.py mark <RUN_DIR> <phase> start|end` for legs, confirmation, consolidation, selection and fixes with [distinct labels](references/phase-timing-rationale.md).

Target 30 minutes for §3. Complete every leg. Leave §7 untimed.

## Render a review stamp

For `/quality-gate render-review-stamp <body-file> [--reviewed <full SHA>]`, run `python3 scripts/pr-review-stamp.py render <body-file>` with the optional reviewed SHA and return stdout.

Read only the local body. Skip review and GitHub writes.

## Usage

```
/quality-gate [--spec <path|none>] [--plan <path|none>] [--tasks <ids>]
              [--base-ref <ref>] [--intent-dir <dir>] [--review-guide <path>] [--runs <n>]
              [--risk-tier-file <path>] [--auto] [--report-only]
```

- Pass `none` to skip spec or plan discovery. Positional `spec_` and `plan_` paths work in either order.
- `--tasks` selects comma-separated `compare-plan-and-tests` IDs (`1,2,5`), defaulting to the current branch's plan entry.
- `--base-ref` selects a branch, tag or SHA.
- `--auto` requires setup defaults and selects auto-solve unless paired with `--report-only`.
- Standalone `--report-only` writes only missing planned tests. For `/pr-review`, colleagues' PRs or uncertain authorship, forbid every fix including tooling and tests regardless of flags or choices. Report everything.

- Enforce permissions before preparation, retries, fallback and handoffs.
- Reject `--auto-solve` immediately with `--auto-solve is retired; use --auto`.

## Review options and risk

### Extra flags

- Reuse [saved intent](#intent-sources) from `--intent-dir`, e.g. `/pr-review`'s `<work dir>/intent`.
- Before dispatch require the posted pre-review comment's verified local `--review-guide` copy to match `<REVIEWED>` at its full `Snapshot do PR` stamp.

  Each worker and lens receives the path and checks claims against source and proof.

  Keep the caller's risk file.
- Use `--runs` only on explicit developer requests for repeats. Default to 1. Accept integers 1-3 only, without clamping.
- Before starting legs, exit nonzero for unknown flags or invalid counts (`-1`, `0`, `4`, `2.5`, `two`). Name the error and allowed range for counts.

### Risk tier

Follow [rate-change-risk](../rate-change-risk/SKILL.md). For a supplied rating file run `check` against reviewed SHA, concern and evidence basis. Reuse the pinned PR basis.

Reuse a caller's failed assessment as `Unknown` for this run. Otherwise accept a verified `check` result or re-rate the entire diff on a cache miss. Write only successful ratings.

On assessment failure or timeout report `Unknown` and the cause in the verdict. Keep strict checks. Permit zero optional fixes and no mutation testing.

Stamp `<REVIEWED>` in `stamp.md` with `Tier: <Low|Medium|High|Unknown>` immediately followed by actual `Runs: <N>`. Reuse this result in §6.2 for matching published heads.

### Concern text

Follow rate-change-risk for trimming and absence. Give every leg the trimmed concern or omit `Focus`.

If supplied focus matches no prepared changed path, add `Concern: no changed file matched` to `stamp.md`.

Start all required legs fresh on the whole diff. Follow [repair scope](references/re-review.md#repair-rounds) thereafter.

### Run count by tier

Repeat [designated judgments](references/prepare-and-dispatch.md#dispatch-the-reviews) N times with shared proof and context for `found by <m> of <N> runs`.

Give [proof-review](../proof-review/SKILL.md) and [pr-proof-section](../pr-proof-section/SKILL.md) the tier for evidence and PR guide file/line limits.

Without a PR omit the read list from verdict findings. This omission causes neither failure nor finding.

## 1. Validate arguments and resolve the review base

Validate flags against [Extra flags](#extra-flags). Require a Git worktree with committed HEAD. Resolve `--base-ref` or run `~/unix-utils/configs/agents-cli/scripts/resolve-base-ref.py`.

Require a commit sharing ancestry with HEAD. Stop with [base errors](references/resolve-spec-plan-base.md#base-ref) before questions or dispatch on failure.

## 2. Resolve documents and choose a fix policy

For each unspecified kind take the sole top-level CWD `spec_*.md` or `plan_*.md` match, otherwise leave absent or resolve ambiguity.

Bundle ambiguous choices and unset policy in one prompt. Auto-solve selects independently confirmed fixes. Report-only reserves other choices for humans.

With `--auto`, stop on ambiguity listing choices and flags. Follow [selection errors](references/resolve-spec-plan-base.md#spec-and-plan).

Print paths and absent kinds. Skip `compare-plan-and-tests` without a plan.

## 3. Prepare shared inputs, then dispatch the legs

Create `<RUN_DIR>` inside the session scratchpad. Its grandparent names the session.

Follow [dispatch](../dispatch-and-verify-agent/SKILL.md) and [reviewer standards](../reviewer-standards/SKILL.md).

Share [history](../../formats/review-history.md) in `<RUN_DIR>/review.json`.

Use `automatic` for authorized repairs including standalone planned tests, `single` for one-off reports and read-only PRs.

Pin legs, checks, criteria and base. Verify inputs and revision independently. Count repeats, confirmation and approvals together. Record [round yield](references/confirmation-pass.md#record-round-yield).

### Record the reviewed commit

For §4.1 and §6.2 pin `REVIEWED=$(git rev-parse HEAD)` before legs or fixes move HEAD.

### Intent sources

Collect intent once per review and re-review. Without PR read available local spec and plan. Skip optional unreferenced sources.

For PRs follow [PR intent collection](references/pr-intent.md) including ticket, stack and retries.

Continue through gaps. Require exact colleague PR head and base. Reuse prepared intent and selected paths across legs and retries.

Retry failed fetches once. If expected sources remain unavailable or readable sources lack purpose and completion criteria, the main agent writes one change-wide finding in `<RUN_DIR>/intent-context.md`.

Use `### 1. 🔴 [Important][auto-review][Intent] Review intent incomplete` with standard body naming unavailable sources, diagnostics, preparation errors and unverifiable intent.

Ask why and how to verify completion when unexplained. Include confirmed broken references. Merge once.

For colleague reviews or confirmed broken references follow [intent reporting](references/pr-intent.md#report-broken-references).

#### 4. Plan and PR rules for correctness-review

For PRs give [correctness-review](../correctness-review/SKILL.md) the [plan and independence rules](references/pr-intent.md#judge-the-pr) with usual routing and source tags.

### Determine review scope

Before legs read open PR descriptions using `python3 scripts/pr-review-stamp.py read <body-file>` (hidden marker then legacy section).

Accept only 40 lowercase hex characters. Without stamp or PR on your branch use the newest complete branch verdict in CWD.

For colleagues follow [remote checkpoints](references/pr-intent.md#restore-colleague-checkpoints).

Require `Reviewed commit: <sha>` and final `## Unreviewed commits` for complete verdicts.

Use complete `Review scope: intent only` for range and intent fingerprint, latest earlier complete code verdict for findings and receipts.

Resume [pending work and repairs](references/re-review.md) before shortcuts. Without stamp review fully. Otherwise [classify and choose range](references/re-review.md). Without code legs continue to §4.1 with any new intent finding.

### Prepare the code reviews

Before reviewers [prepare once](references/prepare-and-dispatch.md#prepare-once) for range, proof, Scouts and planned tests.

PR adapters supply exact-revision CI and guide.

Check headroom, then dispatch [independent report-only legs](references/prepare-and-dispatch.md#dispatch-the-reviews) with distinct paths. Reuse inputs on retries.

## 4. Collect the reports

As each run finishes, verify its verdict or explicit empty result and start [independent confirmation](references/confirmation-pass.md) alongside unfinished legs at `<REVIEWED>`.

Collect [artifacts](references/prepare-and-dispatch.md#collect-the-artifacts) and partial files. Ignore worker messages for reporting.

Retry each failed run alone once including missing or empty files. Count failures once, flag still-missing files and record losses in `<RUN_DIR>/leg-failures.md`.

Follow [retry, counting and failure rules](references/failed-runs-and-multi-run-merge.md). Hold reviews missing mandatory legs, approvals or checks even after merge.

### 4.1. Merge the legs' files into one verdict

For [base merges alone](references/re-review.md#3-the-new-diff) without new intent findings or pending work, verify coverage and approvals before advancing the [intent-only stamp](references/merge-and-verify-verdict.md#write-the-stamp-file).

Write empty `## Findings` and continue to §6.2 and §7.

Require [confirmation](references/confirmation-pass.md) including repeats and empty batches. Resolve disagreements before [merge and verification](references/merge-and-verify-verdict.md).

Replay decisions. Hold incomplete reviews before triage, edits or publication.

On Pass follow [item handling](references/item-lifecycle.md) for Scouts, Side and Harness tasks. Retain inherited and uncertain Scouts until resolved.

### 4.2. Triage the verdict in auto-solve

After verified merge, run [one triage](references/fix-judge.md) only for authorized local auto-solve. Skip fallback, colleagues and `/pr-review`.

Apply the [optional limits](references/fix-selection.md) across authorized new and inherited patches. Exempt mandatory repairs. Verify batch authorization before edits.

## 5. Select required planned tests

Report all findings before filtering IDs. Run `~/unix-utils/configs/agents-cli/scripts/get-test-sdd-dispatch-list.py <verdict>` on merged verdict or original `compare-plan-and-tests` on fallback.

Follow [automatic marks and fallback](references/fix-judge.md#required-planned-tests). Preserve permissions across handoffs.

## 6. Apply through `/address-verdicts`

Require `fail` with `can_review` and confirmed blocker action `repair` per selected ID. Enforce permissions and [challenge or recovery](../dispatch-and-verify-agent/SKILL.md).

Resolve the test command and [repair checks](references/shared-validation.md#repair-checks) before invoking in-session for authorized selections.

- Verified auto-solve triage including empty lists uses `/address-verdicts --marked-in <merged> --auto --test-cmd <cmd>`. Check mark permissions individually.
- Report-only or fallback uses explicit file-pinned planned-test IDs with `--auto --test-cmd <cmd>`. Repeat pinned IDs in `quality-gate required planned-test IDs: <ids>`.

Pass `quality-gate-run-dir: <RUN_DIR>` for [final validation](references/shared-validation.md#final-commit) and [fix verification](references/fix-review.md).

### 6.2. List the fix commits as unreviewed and refresh the description

Complete every stamped verdict after §6. Require [final validation](references/shared-validation.md#final-commit) even without edits.

Set `<FINAL_HEAD>` to validated SHA or `<REVIEWED>` without applied fixes.

Check file ending. Append final `## Unreviewed commits` with `git log --format='%h %s' <REVIEWED>..<FINAL_HEAD>` or `none` in one Edit or apply_patch.

Require [clearance](references/fix-review.md) even without edits.

Only direct developer runs with open PRs can [publish](references/unreviewed-commits-and-refresh.md). Insert pending reasons before the final section. Warn about unpushed fixes in §7.

### Draft PR exception

Before [draft-only clearance](references/shared-validation.md#draft-pr-exception), obtain scoped authority. Reuse one interactive confirmation for both writes.

## 7. Close with a report

Lead with [merged-or-closed warning](references/unreviewed-commits-and-refresh.md#report-publication) if applicable, then timing. Otherwise lead with timing.

End open phases. Paste `scripts/quality-gate-clock.py report <RUN_DIR> --repo <repo name> --branch <branch>` output verbatim or `timing: not measured` on failure.

Point to `scripts/quality-gate-clock.py history`.

Report saved decision, hold reasons and every verdict path including moved sources, rendered metrics verdict, judge in `<RUN_DIR>` and fallback.

Name missing legs including `compare-plan-and-tests` without plan. Show each `<RUN_DIR>/leg-failures.md` line as `<leg> run <n>: FAIL (<reason>)` or `leg failures: none` without file.

On verdict write failure print findings to stdout, report `verdict file: FAIL (write failed: <reason>)` and exit nonzero.

### Timing, files and measured results

Report local source metrics and omissions. Give full PR file count even on re-review or explain gaps. For colleagues give static performance and coupling and mark numeric measurement unavailable.

Report `metrics: FAIL - leg failed (<reason>)` on failure.

For mutation runs or skips report [workload and gaps](references/mutation-evidence.md#report-measurements).

List fixed `[metrics]` findings with SHAs and open records including rejected exceptions. Score each deferred request as failing with `pessimistic, tooling deferred` or `not measured: no language entry`.

Name validation inventory and receipt directory.

Count checks run/reused per commit. Link failed/unavailable results.

Name deferred integration suites with final commit, outcome and receipt.

Give `Publication gate: clear` or `Publication gate: held (<reason>)` linking failing findings or proof, missing evidence and available final local SHA.

Use apply ledger for application time, TDD batches, units and observed RED and GREEN rounds. Mark missing measurements unavailable.

### Findings

Recap each finding in one line with `quality-gate#N [<lens>] (<file>:<lines>)` or fallback `<lens>#N (...)`.

Give each applied SHA and each invalid finding's evidence and reason.

Count applied, skipped, invalid and unresolved by severity.

Include confirmation results and unresolved IDs with reasons.

Report-only groups non-planned-test findings under `Not judged` for selection. Explain unannotated findings stay untouched.

Tell the developer they can mark findings `[AI!]` for a later `/address-verdicts` run or rerun `/quality-gate --auto`.

Report optional fixes against the shared limit. Separate inherited work and exempt mandatory repairs. Link decisions. Count dismissals or print `dismissed: not counted (no judge file)`.

Use `judge: not run (no eligible findings)` for empty success, `judge: FAIL (<reason>)` for errors or `judge: not run (merge fell back)`.

Explain each `/address-verdicts` skip and retry needs per failure. Give ledger `Fix verification` status, original or corrective SHAs and evidence, or `fix verification: not applicable` if nothing landed.

List `compare-plan-and-tests` tests under `Unplanned tests added by the branch`. Never dispatch that finding. Only humans mark it `[Done]`.

Include Important intent findings with unavailable sources and errors or missing intent.

For publication attempts or local-only fixes use [§6.2 outcomes](references/unreviewed-commits-and-refresh.md#report-publication). Otherwise report `description refresh: pending (<reason>)` including unattended report-only.

### Scout leg

Report outcomes from `<RUN_DIR>/scout-outcomes.md` afresh.
- `scout leg: not run (no pending scout)`.
- `scout leg: not run (no tasklist for session <SESSION_ID>)`.
- `scout leg: FAIL (export exited <rc>: <stderr>)`, a failure.
- `scout leg: merge fell back, no scout task deleted`.
- `compare-plan-and-tests: every plan task (no PR entry names <branch>)`.
- `compare-plan-and-tests leg: FAIL (task scoping exited <rc>: <stderr>)`, a failure.

After a successful merge list deleted in-goal IDs with merged verdict path, already-fixed completed IDs with evidence, retained IDs with merge omission or ID check reasons and off-goal IDs alone.

List only TaskList IDs for Scouts from triage, application, fix review or correction. Keep details in TaskList.

## Tools and background

See the [phase clock](scripts/quality-gate-clock.py), [PR stamp tool](scripts/pr-review-stamp.py) and [tests](scripts/tests/) for maintenance.

For design background see [review dispatch and fixes](references/dispatch-and-apply-rationale.md).

## Flowchart (human-facing)

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow for human readers. Skip loading the diagram. Regenerate on workflow changes.
