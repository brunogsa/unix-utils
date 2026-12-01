---
words-budget: 4096
lines-budget: 512
---

# Quality gate flow overview

Quality gate reviews a branch, combines its findings, and applies selected fixes. The [quality-gate skill](../SKILL.md) defines the workflow.

Numbered comments in the pseudo-code match the diagram node IDs.

## Glossary

- **Spec and plan** - Optional review inputs. The spec defines expected behavior. The plan describes implementation and lists planned tests.

- **`--spec` and `--plan`** - Select one path per document or pass `none` to skip discovery for that document.

  A positional path with a `spec_` or `plan_` basename also selects that document.

- **`--tasks`** - Limits the planned-test check to the given comma-separated task IDs. The gate otherwise derives them from the current branch's plan entry.

- **CWD** - Current working directory. The gate searches its top level for each document without an explicit selection.

- **Auto-solve** - Writes missing planned tests and applies every verified Fix ruling.

- **`--report-only`** - Writes missing planned tests and reports other findings for the user to review. Ambiguous document choices can still prompt.

- **`--auto`** - Runs without prompts and selects auto-solve by default. Combine it with `--report-only` for an unattended report-only run.

- **Base ref** - The Git branch, tag, or commit used as the review baseline. The gate detects it automatically unless the caller passes `--base-ref`.

- **`--intent-dir`** - Reuses intent files from an earlier fetch.

- **`--runs`** - Sets the count for repeatable review legs. The default is one, and explicit values from one to three are allowed.

- **`--risk-tier-file`** - Reuses a risk rating validated against the reviewed commit and concern text. The rating sets the required proof depth.

- **PR** - Pull request. Its linked ticket and description can supply review intent.

- **HEAD** - The checked-out commit. The gate records its commit ID before dispatching reviewers or applying fixes.

- **Review leg** - One review check, such as refactor, metrics, or the planned-test check (`test-sdd`).

- **Review stamp** - A record of the reviewed commit and context. The next run uses it to decide whether to review only new changes.

- **Fix-or-Skip judge** - A separate reviewer who decides whether each eligible finding should be fixed.

- **Apply list** - The findings handed to `/address-verdicts`. It includes missing planned tests and any verified Fix rulings.

## Flowchart

[Resolve inputs](#resolve-inputs) → [Prepare the run](#prepare-the-run) → [Dispatch review legs](#dispatch-review-legs) → [Collect results](#collect-results) → [Merge verdicts](#merge-verdicts) → [Select fixes](#select-fixes) → [Apply and report](#apply-and-report)

### Resolve inputs

The branch review needs a Git working tree and a base commit. [Input and base resolution](../references/resolve-spec-plan-base.md).

~~~mermaid
flowchart TD
  n1(["1. Step 1 · Validate flags and explicit paths"]):::start -->|"Invalid"| n1a["1a. Stop with input error"]
  n1 -->|"Valid"| n2{"2. Git working tree, HEAD, and review base valid?"}
  n2 -->|"No"| n2a["2a. Stop with Git or base-ref error"]
  n2 -->|"Yes"| n3["3. Step 2 · Discover unspecified documents in CWD"]
  n3 --> n4{"4. Fix policy or document choice unresolved?"}
  n4 -->|"No"| n5["5. Prepare review with at most one document of each kind"]
  n4 -->|"Yes, with --auto"| n4a["4a. Stop with candidates and selection flags"]
  n4 -->|"Yes, interactive"| n4b["4b. Ask once for unresolved choices"]:::gate
  n4b --> n5

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Prepare the run

[Prepare the run](../SKILL.md#3-dispatch-the-legs-in-parallel) before starting a leg. [Review scope](../references/re-review.md) depends on the previous stamp, pending writes, and whether the intent changed.

If the tracker says a [named ticket](../references/intent-sources.md) is missing, record a broken reference and continue. A server error gets one retry before the run stops.

~~~mermaid
flowchart TD
  n6(["6. Resolved inputs"]):::start --> n7["7. Step 3 · Create run directory"]:::state
  n7 --> n8["8. Record reviewed commit"]:::state
  n8 --> n9{"9. Choose review scope"}
  n9 -->|"Already reviewed"| n9a["9a. Print reviewed commit and exit"]
  n9 -->|"Only base merges"| n9b["9b. Record empty diff and close the run"]
  n9 -->|"Full or new diff"| n10{"10. Read intent sources successfully?"}
  n10 -->|"Fetch failed"| n10a["10a. Stop before dispatch"]
  n10 -->|"Read or ticket missing"| n11["11. Start shared validation and export scouts"]
  n11 --> n12["12. Pass prepared inputs to review dispatch"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Dispatch review legs

[Risk tier and run count](../references/run-count-and-flags.md#risk-tier) control proof depth and repeated dispatches. An unavailable rating defaults to High and is reported.

[Scope planned tests](../references/leg-dispatch-details.md#scope-the-test-sdd-leg) using `--tasks` or the current branch's plan entry. If branch lookup finds no task IDs and exits 0, check every plan task.

~~~mermaid
flowchart TD
  n13(["13. Start eligible legs together after headroom checks"]):::start
  n13 --> n13a["13a. Validate saved risk tier or rate it through review-risk"]:::skill
  n13a --> n13b["13b. Refactor · code-reviewer · agent-pinned · ∥ background"]:::dispatch
  n13a --> n13c["13c. Auto-review · code-reviewer · agent-pinned · ∥ background"]:::dispatch
  n13a --> n13d["13d. Verification evidence · code-reviewer · agent-pinned · ∥ background"]:::dispatch
  n13 -->|"Plan selected"| n13e{"13e. Task scoping succeeded?"}
  n13e -->|"Yes"| n13f["13f. Scoped test presence · test-reviewer · agent-pinned · ∥ background"]:::dispatch
  n13e -->|"Script failed"| n13g["13g. Record test-presence leg failure"]
  n13 -->|"Scouts exported"| n13h["13h. Scout review · code-reviewer · agent-pinned · ∥ background"]:::dispatch
  n13 --> n13i["13i. Start metrics-review in this session"]:::skill
  n13 --> n13j["13j. Run change-coupling script in this session"]:::hook
  n13 --> n13k["13k. AGENTS.md compliance · code-reviewer · agent-pinned · ∥ background"]:::dispatch
  n13b --> n13l["13l. Collect results"]
  n13c --> n13l
  n13d --> n13l
  n13f --> n13l
  n13g --> n13l
  n13h --> n13l
  n13i --> n13l
  n13j --> n13l
  n13k --> n13l

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Collect results

[Collect verdict files](../SKILL.md#4-collect-the-reports) and apply the [retry rules](../references/failed-runs-and-multi-run-merge.md) to each run. Main handles metrics tooling requests before the affected work resumes.

~~~mermaid
flowchart TD
  n14(["14. Dispatched review runs"]):::start --> n15{"15. Step 4 · Run finished with usable output?"}
  n15 -->|"Yes"| n15a["15a. Keep verdict file"]
  n15 -->|"No"| n15b["15b. Retry that run once after headroom check"]
  n15b --> n15c{"15c. Retry succeeded?"}
  n15c -->|"Yes"| n15a
  n15c -->|"No"| n15d["15d. Record run failure"]
  n15d --> n15e{"15e. Leg has any finished run?"}
  n15e -->|"No"| n15e1["15e1. Add an Important finding for missing review"]
  n15e -->|"Yes"| n16["16. Send available files and failures to merge"]
  n15e1 --> n16
  n15a --> n16

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Merge verdicts

[Merge and verify](../references/merge-and-verify-verdict.md) the available verdict files. A failed merge leaves the source verdicts available and the scout tasklist pending.

[Confirmation](../references/confirmation-pass.md) retries and diagnoses failed runs before deciding whether to stop. Each confirmation agent checks findings raised by another agent.

~~~mermaid
flowchart TD
  n17(["17. Available leg results"]):::start --> n18{"18. Any verdict file?"}
  n18 -->|"No"| n22["22. Continue to fix selection"]
  n18 -->|"Yes"| n18a["18a. Dispatch independent confirmation agents by source and chunk · ∥ background"]:::dispatch
  n18a --> n18b{"18b. All source confirmations usable?"}
  n18b -->|"Yes"| n19["19. Count findings in each source"]
  n18b -->|"No"| n18c{"18c. Confirmation succeeds after retries and diagnosis?"}
  n18c -->|"Yes"| n19
  n18c -->|"No"| n18d["18d. Stop with confirmation failure and no merged verdict"]
  n19 --> n19a["19a. Merge findings · code-reviewer · agent-pinned · serial foreground"]:::dispatch
  n19a --> n20["20. Step 4.1 · Assemble and write merged verdict"]:::state
  n20 --> n21{"21. Verdict verification passed?"}
  n21 -->|"Yes"| n21a["21a. Settle confirmations and tasklist items"]
  n21a --> n22
  n21 -->|"No"| n21b["21b. Restore source verdicts and retain scout tasks"]
  n21b --> n22

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Select fixes

[Planned-test findings](../SKILL.md#51-every-missing-planned-test-finding-goes-in-without-triage) always enter the apply list. The [judge](../references/fix-judge.md) can add fixes only after a verified merge in auto-solve mode.

~~~mermaid
flowchart TD
  n23(["23. Merged verdict or source verdicts"]):::start --> n24{"24. Auto-solve with verified merge?"}
  n24 -->|"No"| n28["28. Step 5 · Collect planned-test findings"]
  n24 -->|"Yes"| n25{"25. Preflight found eligible candidates?"}
  n25 -->|"Empty or failed"| n28
  n25 -->|"Yes"| n26["26. Step 4.2 · Back up verdict and dispatch code-reviewer · agent-pinned · serial background"]:::dispatch
  n26 --> n27{"27. Rulings pass verification?"}
  n27 -->|"Yes"| n27a["27a. Record judge scouts and accept Fix rulings"] --> n28
  n27 -->|"No"| n27b["27b. Restore verdict and retry judge once"]
  n27b --> n27c{"27c. Retry passes verification?"}
  n27c -->|"Yes"| n27a
  n27c -->|"No"| n27d["27d. Restore verdict and report judge failure"] --> n28
  n28 --> n29["29. Add accepted fixes and print the complete apply list"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Apply and report

[Apply the full list once](../SKILL.md#6-hand-the-apply-list-to-address-verdicts). [Final commit validation](../references/shared-validation.md#final-commit) controls publication.

[Publication](../references/unreviewed-commits-and-refresh.md) requires a direct developer invocation, an open PR, and confirmation. A developer's own `--auto` confirms on an auto-solve run. Interactive runs ask once.

Check the local commit, PR state, and the latest review stamp before pushing. Recheck the PR head before refreshing the description and mention any local-only commits in the [report](../references/final-report.md).

~~~mermaid
flowchart TD
  n30(["30. Complete apply list"]):::start --> n31{"31. Any findings to apply?"}
  n31 -->|"Yes"| n31a["31a. Step 6 · Run address-verdicts once in this session"]:::skill
  n31 -->|"No"| n32["32. Step 6.2 · Record unreviewed commits in verdict"]:::state
  n31a --> n31b["31b. Verify deferred integration at final commit"]
  n31b --> n31c{"31c. Required proof passes at final commit?"}
  n31c -->|"No"| n31d["31d. Hold publication and report the proof failure"]
  n31c -->|"Yes"| n32
  n31d --> n33["33. Step 7 · Report timing and outcomes"]
  n32 --> n32a{"32a. Direct developer run with an open PR?"}
  n32a -->|"Ineligible or unattended report-only"| n32c["32c. Report pending publication or a held refresh"]
  n32a -->|"Interactive"| n32b["32b. Ask to confirm push and description refresh together"]:::gate
  n32b -->|"Declined"| n32c
  n32b -->|"Confirmed"| n32d{"32d. PR open, local commit unchanged, and stamp still current?"}
  n32a -->|"Developer auto-solve with --auto"| n32d
  n32d -->|"No"| n32c
  n32d -->|"Yes"| n32e{"32e. Pinned commit pushed and still the PR head?"}
  n32e -->|"No"| n32c
  n32e -->|"Yes"| n32f["32f. Refresh description and read it back"]:::state
  n32c --> n33
  n32f --> n33
  n33 --> n34["34. Step 8 · Print done marker"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

## Pseudo-code

Function names represent orchestrator actions. Numbered comments match nodes in the flowchart.

~~~python
def quality_gate(args):
    if not valid_flags_and_explicit_paths(args):                     # 1 · Step 1
        return stop_with_input_error()                               # 1a ·
    base_ref = resolve_base_for_git_worktree_with_head(args.base_ref) # 2 ·
    if not base_ref:
        return stop_with_git_or_base_ref_error()                     # 2a ·

    documents = discover_unspecified_documents_in_cwd(args)          # 3 · Step 2
    policy = fix_policy_from_flags(args)
    if documents.ambiguous or not policy:                            # 4 ·
        if args.auto:
            return stop_with_candidates_and_selection_flags(documents)  # 4a ·
        policy, documents = ask_once_for_unresolved_choices(policy, documents)  # 4b ·
    spec, plan = choose_at_most_one_of_each(documents)                 # 5 ·

    # 6 ·
    # 7 · Step 3
    run_dir = create_run_directory()
    # 8 ·
    reviewed_commit = record_git_head()
    # 9 ·
    review = choose_full_review_or_stamped_diff(run_dir, reviewed_commit, base_ref)
    if review.already_reviewed:
        # 9a ·
        return print_already_reviewed(reviewed_commit)
    if review.only_base_merges:
        # 9b ·
        write_empty_diff_verdict(run_dir, reviewed_commit)
        publish_when_authorized(args, reviewed_commit, final_head=reviewed_commit)
        print_timing_and_findings_report(run_dir)
        return print_done_marker()

    # 10 ·
    intent = read_intent_sources(args, spec, plan)
    if intent.fetch_failed:
        # 10a ·
        return report_failed_intent_fetch()
    # 11 ·
    validation = start_shared_validation(run_dir, reviewed_commit)
    scouts = export_scouts_and_record_outcome(run_dir)

    # 12 ·
    review_inputs = prepare_dispatch_inputs(run_dir, base_ref, review, intent, validation)
    # 13 ·
    runs = start_dispatch_after_headroom_checks(review_inputs, args, plan, scouts)
    # 13l ·
    verdicts = collect_verdicts(runs, run_dir)
    merged = merge_verdicts_or_keep_sources(verdicts, run_dir)
    if merged == CONFIRMATION_FAILED:
        return
    # 22 ·
    # 23 ·
    accepted_fixes = []
    # 24 ·
    if policy == "auto-solve" and merged:
        accepted_fixes = verified_fix_rulings(merged, run_dir)
    elif policy == "auto-solve":
        record_judge_skipped_after_merge_fallback()

    # 28 · Step 5
    findings = planned_test_findings(merged or verdicts.planned_tests) + accepted_fixes
    # 29 ·
    print_apply_list(findings)
    # 30 ·
    apply_ledger = None
    final_head = reviewed_commit
    publication_blocked = False
    # 31 ·
    if findings:
        # 31a · Step 6
        test_command = resolve_test_command()
        apply_ledger = address_verdicts_in_this_session(
            findings, auto=True, test_command=test_command, run_dir=run_dir,
        )
        # 31b ·
        proof = verify_final_commit(run_dir, apply_ledger, test_command)
        final_head = proof.commit
        publication_blocked = not proof.passed
        # 31c ·
        if publication_blocked:
            # 31d ·
            record_publication_held(proof)

    record_fix_review_as_disabled()
    if not publication_blocked:
        publish_when_authorized(args, reviewed_commit, final_head)

    # 33 · Step 7
    print_timing_and_findings_report(run_dir, verdicts, apply_ledger)
    # 34 · Step 8
    print_done_marker()


def publish_when_authorized(args, reviewed_commit, final_head):
    # 32 · Step 6.2
    record_unreviewed_commits_in_verdict(reviewed_commit, final_head)
    # 32a ·
    pr = find_open_pr_for_direct_developer_run(args)
    if not pr or (args.auto and args.report_only):
        return record_pending_publication()                          # 32c ·
    if not args.auto and not confirm_push_and_description(pr):       # 32b ·
        return record_pending_publication()                          # 32c ·
    if not pr_state_commit_and_stamp_still_allow_push(pr, final_head): # 32d ·
        return record_pending_publication()                          # 32c ·
    if not push_pinned_commit_and_confirm_pr_head(pr, final_head):     # 32e ·
        return record_pending_publication()                          # 32c ·
    refresh_and_read_back_description(pr, reviewed_commit, final_head) # 32f ·


def start_dispatch_after_headroom_checks(review_inputs, args, plan, scouts):
    with parallel_after_headroom_checks(review_inputs) as runs:
        rating = runs.start_risk_rating(args)                         # 13a ·
        if plan:
            scope = choose_test_scope(plan, args.tasks)               # 13e ·
            if scope.succeeded:
                runs.dispatch_test_presence(plan, scope.task_ids)    # 13f ·
            else:
                runs.record_test_scope_failure(scope)                # 13g ·
        if scouts.count:
            runs.dispatch_scout_review(scouts)                        # 13h ·
        runs.start_metrics_review()                                  # 13i ·
        runs.start_change_coupling()                                 # 13j ·
        runs.dispatch_repository_instruction_check()                 # 13k ·
        tier, run_count = rating.result()
        runs.dispatch_refactor(tier, run_count)                       # 13b ·
        runs.dispatch_auto_review(tier, run_count)                    # 13c ·
        runs.dispatch_verification_evidence(tier, run_count)          # 13d ·
    return runs


# 14 ·
def collect_verdicts(runs, run_dir):
    verdicts = []
    for leg in runs.legs:
        finished_runs = []
        for run in finish_runs_and_resolve_tooling_requests(leg):
            # 15 · Step 4
            if not run.has_usable_verdict:
                # 15b ·
                # 15c ·
                run = retry_once_after_headroom_check(run)
            if run.has_usable_verdict:
                # 15a ·
                finished_runs.append(run)
            else:
                # 15d ·
                record_failed_run(run_dir, run)

        # 15e ·
        if finished_runs:
            verdicts.append(combine_finished_runs(leg, finished_runs))
        else:
            # 15e1 ·
            record_missing_leg_finding(run_dir, leg)

    # 16 ·
    return group_verdicts_by_lens(verdicts)


# 17 ·
def merge_verdicts_or_keep_sources(verdicts, run_dir):
    # 18 ·
    if not verdicts:
        return None

    confirmations = dispatch_independent_source_confirmations(verdicts) # 18a ·
    if not all_confirmations_usable(confirmations):                    # 18b ·
        confirmations = retry_and_diagnose(confirmations)              # 18c ·
        if not all_confirmations_usable(confirmations):
            report_confirmation_failure_without_merge(confirmations) # 18d ·
            return CONFIRMATION_FAILED

    counts = count_findings_per_source(verdicts)                       # 19 ·
    merged_findings = dispatch_merge_reviewer(verdicts, counts)        # 19a ·
    # 20 · Step 4.1
    merged = assemble_and_write_verdict(merged_findings, run_dir)
    # 21 ·
    if not verify_merge_with_one_prose_retry(merged, verdicts):
        # 21b ·
        restore_source_verdicts_and_retain_scout_tasks(verdicts, merged, run_dir)
        return None

    move_refactor_and_auto_review_sources_into_run_directory(verdicts, run_dir)
    # 21a ·
    settle_confirmations_and_tasklist_items(merged, run_dir)
    return merged


def verified_fix_rulings(merged, run_dir):
    # 25 ·
    candidates = preflight_judge_candidates(merged)
    if candidates.failed or not candidates.ids:
        record_preflight_outcome(candidates)
        return []

    # 26 · Step 4.2
    backup = backup_pre_judge_verdict(merged, run_dir)
    ruling = run_and_verify_judge(merged, candidates)
    # 27 ·
    if not ruling.passed:
        # 27b ·
        restore_pre_judge_verdict(backup, merged)
        ruling = run_and_verify_judge(merged, candidates, prior_failure=ruling.reason)

    # 27c ·
    if not ruling.passed:
        restore_pre_judge_verdict(backup, merged)
        # 27d ·
        record_judge_failure(ruling)
        return []

    # 27a ·
    record_judge_scouts(ruling)
    selected_fixes = select_fix_ruled_findings(merged)
    if selected_fixes.failed:
        record_judge_failure(selected_fixes)
        return []

    return selected_fixes.findings
~~~
