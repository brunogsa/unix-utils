---
words-budget: 4096
lines-budget: 1024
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

- **Auto-solve** - Writes missing planned tests and uses the verdict's AI markers to address selected findings.

- **`--report-only`** - Writes missing planned tests and reports other findings for the user to review. Ambiguous document choices can still prompt.

- **`--auto`** - Runs without prompts and selects auto-solve by default. Combine it with `--report-only` for an unattended report-only run.

- **Base ref** - The Git branch, tag, or commit used as the review baseline. The gate detects it automatically unless the caller passes `--base-ref`.

- **`--intent-dir`** - Reuses intent files and recorded source failures from an earlier fetch.

- **`--runs`** - Sets the count for repeatable review legs. The default is one, and explicit values from one to three are allowed.

- **`--risk-tier-file`** - Reuses a risk rating validated against the reviewed commit and concern text. The rating sets the required proof depth.

- **PR** - Pull request. Its linked ticket and description can supply review intent.

- **HEAD** - The checked-out commit. The gate records its commit ID before dispatching reviewers or applying fixes.

- **Review leg** - One review check, such as refactor, metrics, or the planned-test check (`test-sdd`).

- **Review stamp** - The `Reviewed commit: <sha>` line. A later run can review only changes after that commit while it remains in the current history.

- **Shared validation** - Runs each distinct repo check once for the same commit, command, scope, and environment. Review legs reuse its result and log.

- **Scout export** - Copies open TaskList scouts for classification. The scout leg turns actionable scouts tied to the reviewed change into findings. Off-scope scouts stay on TaskList.

- **Merged verdict verification** - Checks that the file exists and is nonempty, finding bodies pass the format checks, counts reconcile with the sources, and each finding has one lens tag.

- **Triage judge** - Reads the human-facing verdict and proposes an `AI!` fix, `AI` note, or `AI?` question for each eligible finding. Main validates the proposals before marking headings.

- **Fix review** - The verification result for landed fixes returned by `/address-verdicts`.

- **Context finding**. One Important finding records that an expected intent source failed or the available sources could not establish why the change is needed.

- **Machine headroom**. A resource check must return GO before each dispatch or retry. A run held after three waits is recorded as failed.

- **Confirmation and lens tag**. A confirmation agent checks another agent's findings. A lens tag identifies the review check that produced a finding.

- **Merge fallback**. If the combined verdict fails verification, retain each leg's verdict. The developer's own branch can still receive the required planned-test fixes.

- **Final-commit proof**. Required deferred checks must pass on the final local commit.

- **Pinned commit**. Publication verifies that the exact final commit reaches the PR head before refreshing its description.

- **Done marker**. Indicates that the gate finished reporting. Commits added after the review stamp are listed for the next review.

- **∥ background dispatch**. Review agents can run simultaneously while the main session measures metrics and reads results.

- **Agent-pinned and serial foreground**. The agent definition selects its model. Foreground execution waits for each agent before proceeding.

- **Change coupling**. A review check for files that typically change together and may need to be included in the same change.

## Flowchart

### Overall flow

~~~mermaid
flowchart TD
  resolve["Resolve inputs"]:::start
  prepare["Prepare the run"]
  dispatch["Dispatch review legs"]
  collect["Collect results"]
  merge["Merge verdicts"]
  select["Select fixes"]
  apply["Apply and report"]
  stop(["Report early outcome and stop"])

  resolve -->|"Inputs and fix policy resolved"| prepare
  resolve -->|"Invalid or unresolved inputs"| stop
  prepare -->|"Full review or new diff"| dispatch
  prepare -->|"New context finding only"| merge
  prepare -->|"Head already reviewed or only base merges"| stop
  dispatch -->|"Parallel leg results and failed runs"| collect
  collect -->|"Usable verdicts and recorded failures"| merge
  merge -->|"Verified verdict, merge fallback, or no source verdict"| select
  merge -->|"Source confirmation fails after retry"| stop
  select -->|"Eligible fixes or report-only outcome"| apply

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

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

On your own open PR, look first in the description's `## Unreviewed commits`, then in the newest complete local verdict. For a colleague's PR, [PR review](../../pr-review/SKILL.md) copies the previous local verdict into the fresh clone and reads its stamp there.

At the same head, unchanged intent and no pending writes let the gate skip the legs. With new commits, review the diff after the stamp, excluding changes brought in by base-branch merges. A missing prior verdict or a stamp outside the current history requires a full review. [Checkpoint rules](../references/re-review.md)

An intent-only verdict can advance the stamp while the last complete code verdict preserves prior findings and posting receipts.

Retry each failed [intent-source fetch](../references/intent-sources.md) once. Continue with available sources and one Important finding if an expected source remains unavailable or none establish intent. An authenticated missing ticket gets a broken-reference entry.

~~~mermaid
flowchart TD
  n6(["6. Resolved inputs"]):::start --> n7["7. Step 3 · Create run directory"]:::state
  n7 --> n8["8. Record reviewed commit"]:::state
  n8 --> n10["10. Read intent sources, retry failed fetches once"]
  n10 --> n10a{"10a. Expected source unavailable or usable intent missing?"}
  n10a -->|"Yes"| n10b["10b. Add one Important context finding"]
  n10b --> n9{"9. Choose review scope"}
  n10a -->|"No"| n9
  n9 -->|"Already reviewed"| n9a["9a. Print reviewed commit and exit"]
  n9 -->|"Only base merges"| n9b["9b. Record empty diff and close the run"]
  n9 -->|"Skip code legs, new context finding"| n9c["9c. Send context finding to verdict"]
  n9 -->|"Full or new diff"| n11["11. Start shared validation and copy open TaskList scouts"]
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

Apply the [headroom decision](../references/leg-dispatch-details.md#machine-headroom-before-each-leg) before each dispatch, retry, and checker run. A GO covers legs started in the same turn. After three waits without GO, record the held run as failed.

Called skills · [review-risk](../../review-risk/SKILL.md), [refactor](../../refactor/assets/flowchart.md), [auto-review](../../auto-review/assets/flowchart.md), [test-sdd](../../test-sdd/assets/flowchart.md), [metrics-review](../../metrics-review/assets/flowchart.md).

~~~mermaid
flowchart TD
  n13(["13. Ready to dispatch review legs"]):::start --> n13m{"13m. Machine headroom gives GO?"}
  n13m -->|"Waits exhausted"| n13n["13n. Record held run as failed"]
  n13m -->|"GO"| n13a["13a. Validate saved tier or call /review-risk"]:::skill
  n13a --> n13b["13b. /refactor · reviewer · agent-pinned · ∥ background"]:::skill
  n13a --> n13c["13c. /auto-review · reviewer · agent-pinned · ∥ background"]:::skill
  n13a --> n13d["13d. Verification evidence · reviewer · agent-pinned · ∥ background"]:::dispatch
  n13m -->|"GO, plan selected"| n13e{"13e. Task scoping succeeded?"}
  n13e -->|"Yes"| n13f["13f. /test-sdd · test-reviewer · agent-pinned · ∥ background"]:::skill
  n13e -->|"Script failed"| n13g["13g. Record test-presence leg failure"]
  n13m -->|"GO, open scouts copied"| n13h["13h. Scout review · reviewer · agent-pinned · ∥ background"]:::dispatch
  n13m -->|"GO"| n13i["13i. /metrics-review in this session"]:::skill
  n13m -->|"GO"| n13j["13j. Run change-coupling script in this session"]:::hook
  n13m -->|"GO"| n13k["13k. AGENTS.md compliance · reviewer · agent-pinned · ∥ background"]:::dispatch
  n13b --> n13l["13l. Collect results"]
  n13c --> n13l
  n13d --> n13l
  n13f --> n13l
  n13g --> n13l
  n13h --> n13l
  n13i --> n13l
  n13j --> n13l
  n13k --> n13l
  n13n --> n13l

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
  n15 -->|"No"| n15h{"15h. Machine headroom gives GO for retry?"}
  n15h -->|"Waits exhausted"| n15d
  n15h -->|"GO"| n15b["15b. Retry that run once"]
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
  n19 --> n19a["19a. Merge findings · reviewer · agent-pinned · serial foreground"]:::dispatch
  n19a --> n20["20. Step 4.1 · Assemble and write merged verdict"]:::state
  n20 --> n21{"21. File, finding bodies, counts, and lens tags valid?"}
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

[Planned-test findings](../SKILL.md) retain their required apply path on the developer's own branch, including on report-only and merge fallback. A colleague's PR review leaves the branch as reviewed.

After a verified auto-solve merge, the [triage judge](../references/fix-judge.md) reads the human-facing verdict and proposes markers. Main edits only eligible headings after validation. New scouts from triage, application, and fix review go directly to TaskList.

~~~mermaid
flowchart TD
  n23(["23. Merged verdict or source verdicts"]):::start --> n24{"24. Auto-solve with verified merge?"}
  n24 -->|"No"| n28["28. Keep required planned-test findings"]
  n24 -->|"Yes"| n25{"25. Preflight found eligible candidates?"}
  n25 -->|"Empty or failed"| n28
  n25 -->|"Yes"| n26["26. Judge reads verdict · reviewer · agent-pinned · serial background"]:::dispatch
  n26 --> n27{"27. Proposals match each eligible heading exactly once?"}
  n27 -->|"Yes"| n27a["27a. Add validated AI markers to verdict headings"]:::state
  n27 -->|"No"| n27b["27b. Retry the read-only judge once"]
  n27b --> n27c{"27c. Retry proposals valid?"}
  n27c -->|"Yes"| n27a
  n27c -->|"No"| n27d["27d. Report judge failure, keep planned-test selection"] --> n28
  n27a --> n28
  n28 --> n29["29. Prepare exact verdict path or planned-test IDs"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Apply and report

[/address-verdicts](../../address-verdicts/assets/flowchart.md) takes `--marked-in <path>` or the exact required planned-test IDs on fallback. Quality-gate uses its verification result and [final commit validation](../references/shared-validation.md#final-commit) to decide whether it can publish.

[Publication](../references/unreviewed-commits-and-refresh.md) requires a direct developer invocation, an open PR, and confirmation. A developer's own `--auto` confirms on an auto-solve run. Interactive runs ask once.

Check the local commit, PR state, and the latest review stamp before pushing. Recheck the PR head before refreshing the description and mention any local-only commits in the [report](../references/final-report.md).

~~~mermaid
flowchart TD
  n30(["30. Selection ready"]):::start --> n31{"31. Any findings to apply?"}
  n31 -->|"Yes"| n31a["31a. /address-verdicts with the selected findings"]:::skill
  n31 -->|"No"| n32["32. Step 6.2 · Record unreviewed commits in verdict"]:::state
  n31a -->|"Fix outcomes and verification status"| n31b["31b. Verify deferred integration at final commit"]
  n31b --> n31c{"31c. Fix verification and required final proof clear?"}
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
    # 10 ·
    intent = read_intent_sources_retrying_each_failed_fetch_once(args, spec, plan)
    context_finding = None
    # 10a ·
    if intent.expected_source_unavailable or not intent.established:
        context_finding = record_important_context_finding(intent)    # 10b ·
    # 9 ·
    checkpoint = load_stamp_and_prior_findings(args)
    review = choose_full_review_or_stamped_diff(checkpoint, reviewed_commit, base_ref, intent)

    if review.skips_code_legs and context_finding and context_finding.is_new:
        verdicts = context_finding_source(context_finding)            # 9c ·
    elif review.already_reviewed:
        return print_already_reviewed(reviewed_commit)                # 9a ·
    elif review.only_base_merges:
        write_intent_only_empty_diff_verdict(run_dir, reviewed_commit) # 9b ·
        publish_when_authorized(args, reviewed_commit, final_head=reviewed_commit)
        print_timing_and_findings_report(run_dir)
        return print_done_marker()
    else:
        # 11 ·
        validation = start_shared_validation(run_dir, reviewed_commit)
        scouts = copy_open_tasklist_scouts(run_dir)
        # 12 ·
        review_inputs = prepare_dispatch_inputs(run_dir, base_ref, review, intent, validation)
        runs = dispatch_review_legs(review_inputs, args, plan, scouts)
        verdicts = collect_verdicts(runs, run_dir, context_finding)    # 13l ·

    merged = merge_verdicts_or_keep_sources(verdicts, run_dir, review.scope)
    if merged == CONFIRMATION_FAILED:
        return
    # 22 ·
    # 23 ·
    triage_ok = False
    # 24 ·
    if policy == "auto-solve" and merged:
        triage_ok = add_verified_triage_markers(merged, run_dir)
    elif policy == "auto-solve":
        record_judge_skipped_after_merge_fallback()

    # 28 · Step 5
    planned = required_planned_test_ids(args, merged or verdicts.planned_tests)
    # 29 ·
    selection = marked_verdict_with_required_tests(merged, planned) if triage_ok else planned
    # 30 ·
    apply_ledger = None
    final_head = reviewed_commit
    publication_blocked = False
    # 31 ·
    if selection.has_findings:
        # 31a · Step 6
        test_command = resolve_test_command()
        apply_ledger = address_verdicts_in_this_session(
            selection, auto=True, test_command=test_command, run_dir=run_dir,
        )
        # 31b ·
        proof = verify_final_commit(run_dir, apply_ledger, test_command)
        final_head = proof.commit
        publication_blocked = not proof.passed or apply_ledger.holds_publication
        # 31c ·
        if publication_blocked:
            # 31d ·
            record_publication_held(proof)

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
        return record_pending_publication()
    if not pr_state_commit_and_stamp_still_allow_push(pr, final_head): # 32d ·
        return record_pending_publication()
    if not push_pinned_commit_and_confirm_pr_head(pr, final_head):     # 32e ·
        return record_pending_publication()
    refresh_and_read_back_description(pr, reviewed_commit, final_head) # 32f ·


# 13 ·
def dispatch_review_legs(review_inputs, args, plan, scouts):
    with parallel_dispatch(review_inputs) as runs:
        # 13m ·
        if not machine_headroom_gives_go():
            runs.record_held_dispatch_as_failed()                    # 13n ·
            return runs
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
def collect_verdicts(runs, run_dir, context_finding):
    verdicts = context_finding_source(context_finding)
    for leg in runs.legs:
        finished_runs = []
        for run in finish_runs_and_resolve_tooling_requests(leg):
            # 15 · Step 4
            if not run.has_usable_verdict and machine_headroom_gives_go(): # 15h ·
                # 15b ·
                run = retry_once(run)
            # 15c ·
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
def merge_verdicts_or_keep_sources(verdicts, run_dir, review_scope):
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
    merged = assemble_and_write_verdict(merged_findings, run_dir, review_scope)
    # 21 ·
    if not verify_merge_with_one_prose_retry(merged, verdicts):
        # 21b ·
        restore_source_verdicts_and_retain_scout_tasks(verdicts, merged, run_dir)
        return None

    move_refactor_and_auto_review_sources_into_run_directory(verdicts, run_dir)
    # 21a ·
    settle_confirmations_and_tasklist_items(merged, run_dir)
    return merged


def add_verified_triage_markers(merged, run_dir):
    # 25 ·
    candidates = preflight_judge_candidates(merged)
    if candidates.failed or not candidates.ids:
        record_preflight_outcome(candidates)
        return not candidates.failed

    # 26 · Step 4.2
    proposals = ask_triage_judge_to_read_verdict(merged, candidates)
    file_new_scouts_on_tasklist(proposals.scouts)
    # 27 ·
    if not proposals_match_each_eligible_heading_once(proposals, candidates, merged):
        proposals = retry_read_only_triage_judge(merged, candidates)  # 27b ·
        file_new_scouts_on_tasklist(proposals.scouts)
        # 27c ·
        if not proposals_match_each_eligible_heading_once(proposals, candidates, merged):
            record_judge_failure(proposals)                           # 27d ·
            return False

    apply_validated_markers_to_headings(merged, proposals)             # 27a ·
    return True
~~~
