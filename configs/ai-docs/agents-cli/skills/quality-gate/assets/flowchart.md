# Quality gate flow overview

Quality gate runs review legs in parallel, merges their evidence, and applies planned-test findings in both modes. Auto-solve also applies findings that pass the Fix-or-Skip judge. The [quality-gate skill](../SKILL.md) defines the workflow.

[Resolve inputs](#1-resolve-inputs) → [Prepare and dispatch](#2-prepare-and-dispatch) → [Collect results](#3-collect-results) → [Merge verdicts](#4-merge-verdicts) → [Select fixes](#5-select-fixes) → [Apply and report](#6-apply-and-report)

## 1. Resolve inputs

The [mode and input rules](../SKILL.md#1-ask-about-auto-solve---first-before-anything-else) determine whether the caller can answer prompts. [Base resolution](../references/resolve-spec-plan-base.md) allows a metrics-only run outside Git.

~~~mermaid
flowchart TD
  Entry(["Validate flags"]) -->|Invalid| StopFlags["Stop with flag error"]
  Entry -->|Valid| Mode["Use mode flag or ask once"]
  Mode --> Inputs{"Multiple specs or plans?"}
  Inputs -->|No| Git{"Inside Git?"}
  Inputs -->|Mode flag supplied| Drop["Proceed without the ambiguous kind"]
  Inputs -->|Interactive| Pick["Ask which paths to use"]
  Drop --> Git
  Pick --> Git
  Git -->|No| MetricsOnly["Prepare metrics-only run"]
  Git -->|Yes| Base{"Base ref resolved?"}
  Base -->|Yes| Prepare["Prepare review"]
  Base -->|Interactive failure| AskBase["Ask for base ref"] --> Prepare
  Base -->|Mode flag supplied and resolution failed| StopBase["Stop with base-ref error"]
~~~

## 2. Prepare and dispatch

[Prepare the run](../SKILL.md#3-dispatch-the-legs-in-parallel) before starting a leg. [Review scope](../references/re-review.md) depends on the previous stamp, pending writes, and whether the intent changed. A [missing ticket](../references/intent-sources.md) yields a broken-reference finding and the run continues.

~~~mermaid
flowchart TD
  Input(["Resolved inputs"]) --> RunDir["Create run directory"]
  RunDir --> Git{"Inside Git?"}
  Git -->|No| Metrics["Run metrics leg only"]
  Git -->|Yes| Head["Record reviewed commit"]
  Head --> Scope{"Choose review scope"}
  Scope -->|Already reviewed| Stop["Print reviewed commit and exit"]
  Scope -->|Only base merges| Empty["Record empty diff and close the run"]
  Scope -->|Full or new diff| Intent{"Read intent sources successfully?"}
  Intent -->|Fetch failed| Abort["Stop before dispatch"]
  Intent -->|Read or ticket missing| Prepare["Start shared validation and export scouts"]
  Prepare --> Dispatch["Start eligible legs together after headroom checks"]
  Metrics --> Collect["Collect results"]
  Dispatch --> Collect
~~~

## 3. Collect results

[Collect verdict files](../SKILL.md#4-collect-the-reports) and apply the [retry rules](../references/failed-runs-and-multi-run-merge.md) to each run. Main handles metrics tooling requests before the affected work resumes.

~~~mermaid
flowchart TD
  Runs(["Dispatched review runs"]) --> Ready{"Run finished with usable output?"}
  Ready -->|Yes| Keep["Keep verdict file"]
  Ready -->|No| Retry["Retry that run once after headroom check"]
  Retry --> Passed{"Retry succeeded?"}
  Passed -->|Yes| Keep
  Passed -->|No| Record["Record run failure"]
  Record --> NoneFinished{"Leg has any finished run?"}
  NoneFinished -->|No| Finding["Add an Important finding for missing review"]
  NoneFinished -->|Yes| Merge["Send available files and failures to merge"]
  Finding --> Merge
  Keep --> Merge
~~~

## 4. Merge verdicts

[Merge and verify](../references/merge-and-verify-verdict.md) the available verdict files. A failed merge leaves the source verdicts available and the scout tasklist pending.

~~~mermaid
flowchart TD
  Results(["Available leg results"]) --> Files{"Any verdict file?"}
  Files -->|No| Select["Continue to fix selection"]
  Files -->|Yes| Count["Count findings in each source"]
  Count --> Merge["Merge findings and assemble verdict"]
  Merge --> Verified{"Verdict verification passed?"}
  Verified -->|Yes| Confirm["Settle confirmations and tasklist items"]
  Confirm --> Select
  Verified -->|No| Fallback["Restore source verdicts and retain scout tasks"]
  Fallback --> Select
~~~

## 5. Select fixes

[Planned-test findings](../SKILL.md#51-every-missing-planned-test-finding-goes-in-without-triage) always enter the apply list. The [judge](../references/fix-judge.md) can add fixes only after a verified merge in auto-solve mode.

~~~mermaid
flowchart TD
  Start(["Merged verdict or source verdicts"]) --> Mode{"Auto-solve with verified merge?"}
  Mode -->|No| Tests["Collect planned-test findings"]
  Mode -->|Yes| Candidates{"Preflight found eligible candidates?"}
  Candidates -->|Empty or failed| Tests
  Candidates -->|Yes| Judge["Back up verdict and run judge"]
  Judge --> Verified{"Rulings pass verification?"}
  Verified -->|Yes| Accept["Record judge scouts and accept Fix rulings"] --> Tests
  Verified -->|No| Retry["Restore verdict and retry judge once"]
  Retry --> RetryPassed{"Retry passes verification?"}
  RetryPassed -->|Yes| Accept
  RetryPassed -->|No| Restore["Restore verdict and report judge failure"] --> Tests
  Tests --> Print["Add accepted fixes and print the complete apply list"]
~~~

## 6. Apply and report

[Apply the full list once](../SKILL.md#6-hand-the-apply-list-to-address-verdicts). [Final commit validation](../references/shared-validation.md#final-commit) controls [publication](../references/unreviewed-commits-and-refresh.md). Close with the [timing and findings report](../references/final-report.md).

~~~mermaid
flowchart TD
  Start(["Complete apply list"]) --> Apply{"Any findings to apply?"}
  Apply -->|Yes| Delegate["Run address-verdicts once in this session"]
  Apply -->|No| Stamp{"Reviewed commit recorded?"}
  Delegate --> Verify["Verify deferred integration at final commit"]
  Verify --> Proof{"Required proof passes at final commit?"}
  Proof -->|No| Hold["Hold publication and report the proof failure"]
  Proof -->|Yes| Stamp
  Stamp -->|Yes| Publish["Record unreviewed commits and refresh when authorized"]
  Stamp -->|No| Report["Report timing, outcomes, and done marker"]
  Hold --> Report
  Publish --> Report
~~~

## Pseudocode

The function names describe the steps in the linked skill sections.

~~~python
def quality_gate(args):
    reject_retired_or_conflicting_flags(args)
    mode = use_mode_flag_or_ask_once(args)
    spec, plan = resolve_inputs(args, ask_on_ambiguity=not args.mode_flag)
    in_git = inside_git_repository()
    base_ref = resolve_base_ref_or_stop(args) if in_git else None

    run_dir = create_run_directory()
    reviewed_commit = record_git_head() if in_git else None
    if in_git:
        review = choose_full_review_or_stamped_diff(run_dir, reviewed_commit, base_ref)
        if review.already_reviewed:
            return print_already_reviewed(reviewed_commit)
        if review.only_base_merges:
            write_empty_diff_verdict(run_dir, reviewed_commit)
            record_unreviewed_commits_and_refresh_when_authorized(
                reviewed_commit, final_head=reviewed_commit,
            )
            print_timing_and_findings_report(run_dir)
            return print_done_marker()

        intent = read_intent_sources_or_stop(args, spec, plan)
        validation = start_shared_validation(run_dir, reviewed_commit)
        scouts = export_scouts_and_record_outcome(run_dir)
        legs = select_review_legs(args, plan, scouts, reviewed_commit)
    else:
        review, intent, validation = None, None, None
        legs = [metrics_leg]

    runs = start_legs_together_after_headroom_checks(
        legs, run_dir, base_ref, review, intent, validation,
    )
    verdicts = collect_verdicts(runs, run_dir)
    merged = merge_verdicts_or_keep_sources(verdicts, run_dir)
    accepted_fixes = []
    if mode == "auto-solve" and merged:
        accepted_fixes = verified_fix_rulings(merged, run_dir)
    elif mode == "auto-solve":
        record_judge_skipped_after_merge_fallback()

    findings = planned_test_findings(merged or verdicts.planned_tests) + accepted_fixes
    print_apply_list(findings)
    apply_ledger = None
    final_head = reviewed_commit
    publication_blocked = False
    if findings:
        test_command = resolve_test_command()
        apply_ledger = address_verdicts_in_this_session(
            findings, auto=True, test_command=test_command, run_dir=run_dir,
        )
        proof = verify_final_commit(run_dir, apply_ledger, test_command)
        final_head = proof.commit
        publication_blocked = not proof.passed
        if publication_blocked:
            record_publication_held(proof)

    record_fix_review_as_disabled()
    if reviewed_commit and not publication_blocked:
        record_unreviewed_commits_and_refresh_when_authorized(reviewed_commit, final_head)

    print_timing_and_findings_report(run_dir, verdicts, apply_ledger)
    print_done_marker()


def collect_verdicts(runs, run_dir):
    verdicts = []
    for leg in runs.legs:
        finished_runs = []
        for run in finish_runs_and_resolve_tooling_requests(leg):
            if not run.has_usable_verdict:
                run = retry_once_after_headroom_check(run)
            if run.has_usable_verdict:
                finished_runs.append(run)
            else:
                record_failed_run(run_dir, run)

        if finished_runs:
            verdicts.append(combine_finished_runs(leg, finished_runs))
        else:
            record_missing_leg_finding(run_dir, leg)

    return group_verdicts_by_lens(verdicts)


def merge_verdicts_or_keep_sources(verdicts, run_dir):
    if not verdicts:
        return None

    merged = assemble_verdict_with_source_counts(verdicts, run_dir)
    if not verify_merge_with_one_prose_retry(merged, verdicts):
        restore_source_verdicts_and_retain_scout_tasks(verdicts, merged, run_dir)
        return None

    move_refactor_and_auto_review_sources_into_run_directory(verdicts, run_dir)
    settle_confirmations_and_tasklist_items(merged, run_dir)
    return merged


def verified_fix_rulings(merged, run_dir):
    candidates = preflight_judge_candidates(merged)
    if candidates.failed or not candidates.ids:
        record_preflight_outcome(candidates)
        return []

    backup = backup_pre_judge_verdict(merged, run_dir)
    ruling = run_and_verify_judge(merged, candidates)
    if not ruling.passed:
        restore_pre_judge_verdict(backup, merged)
        ruling = run_and_verify_judge(merged, candidates, prior_failure=ruling.reason)

    if not ruling.passed:
        restore_pre_judge_verdict(backup, merged)
        record_judge_failure(ruling)
        return []

    record_judge_scouts(ruling)
    selected_fixes = select_fix_ruled_findings(merged)
    if selected_fixes.failed:
        record_judge_failure(selected_fixes)
        return []

    return selected_fixes.findings
~~~
