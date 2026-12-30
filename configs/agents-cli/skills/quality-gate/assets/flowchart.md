---
words-budget: off
lines-budget: off
---

# Quality gate flow overview

The [quality-gate skill](../SKILL.md) takes precedence. Match each numbered step to its pseudo-code comment. Green adds a step, yellow changes one and gray dashes remove a step or route.

## Glossary

- **Agent dispatch** uses the model specified for each agent. Background agents (∥) run alongside the main session. Serial foreground dispatch waits for each agent to finish before starting the next.

- **`--auto`** uses explicit choices and defaults without prompting. It selects auto-solve unless the caller also passes `--report-only`.

- **Auto-solve** writes missing planned tests and uses the verdict's AI markers to address selected findings.

- **Base ref** is the Git branch, tag or commit used as the review baseline. The gate detects it unless the caller passes `--base-ref`.

- **Change coupling** checks for files that usually change together and may belong in the same change.

- **Context finding** records an unavailable intent source or missing explanation for the change. The gate reports one Important finding for these gaps.

- **Final-commit proof** shows that required checks deferred until the final local commit passed on that commit.

- **Fix review** is the independent check on committed fixes. `/address-verdicts` returns its result.

- **Machine headroom** measures the resources available for a review agent or check. If the machine still lacks resources after three waits, the run records a failure.

- **Merged verdict verification** checks that the file exists and is nonempty, finding bodies pass format checks, counts agree with sources and each finding has one lens tag.

- **`--report-only`** permits missing planned tests locally. All `/pr-review` and colleague reviews forbid edits.

- **Review leg** means one check such as refactor-check, metrics-review or compare-plan-and-tests.

- **Review stamp** is the `Reviewed commit: <sha>` line. While that commit remains in the current history, later runs can review only changes after it.

- **Scout export** copies open TaskList Scouts for classification. The Scout leg reports actionable Scouts tied to the reviewed change as findings. Other Scouts stay on the TaskList.

- **Shared validation** runs each distinct repository check once for the same commit, command, scope and environment. Review legs reuse the result and log.

- **Triage judge** reads the verdict and proposes an `AI!` fix, `AI` note or `AI?` question for each eligible finding. The main agent validates proposals before marking headings.

## Flowchart

### Overall flow

~~~mermaid
flowchart TD
  resolve["Resolve inputs"]:::start
  prepare["Prepare the run"]
  dispatch["Dispatch review legs"]
  collect["Confirm each result as it arrives"]
  merge["Merge verdicts"]
  select["Select fixes"]
  apply["Apply and report"]
  stop(["Report early outcome and stop"])

  resolve -->|"Inputs and fix policy resolved"| prepare
  resolve -->|"Invalid or unresolved inputs"| stop
  prepare -->|"Full review or new diff"| dispatch
  prepare -->|"New context finding only"| collect
  prepare -->|"Completed checkpoint without open work"| stop
  dispatch -->|"Each completed run"| collect
  collect -->|"All runs and confirmations accounted for"| merge
  merge -->|"Verified verdict, merge fallback, or no source verdict"| select
  merge -->|"Pending judgment, missing evidence or blocked"| stop
  apply -->|"Authorized batch under shared history"| focus["Check repairs and callers within /address-verdicts"]:::added
  apply -->|"No edits"| finish
  focus -->|"Return evidence and final decision"| finish["Report and hold unresolved publication"]:::changed
  apply -.-> once["Accept one verification pass"]:::removed
  subgraph Legend
    direction LR
    added["Added"]:::added
    changed["Changed"]:::changed
    removed["Removed"]:::removed
  end
  classDef added fill:#d5e8d4,stroke:#82b366
  classDef changed fill:#fff2cc,stroke:#d6b656
  classDef removed fill:#eeeeee,stroke:#999999,stroke-dasharray:5 5
  select -->|"Eligible fixes or report-only outcome"| apply

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

[Resolve inputs](#resolve-inputs) → [Prepare the run](#prepare-the-run) → [Prepare shared inputs](#prepare-shared-inputs) → [Dispatch review legs](#dispatch-review-legs) → [Collect results](#collect-results) → [Merge verdicts](#merge-verdicts) → [Select fixes](#select-fixes) → [Apply and report](#apply-and-report)

### Resolve inputs

The branch review needs a Git working tree and a base commit. [Input and base resolution](../references/resolve-spec-plan-base.md).

The spec and plan are optional. Use `--spec`, `--plan` or paths with a `spec_` or `plan_` basename to select them.
Use `none` to skip discovery for that document. Otherwise the gate searches the top level of the current working directory (CWD).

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

[Prepare the run](../SKILL.md#3-prepare-shared-inputs-then-dispatch-the-legs) before starting a leg. [Review scope](../references/re-review.md) depends on the previous stamp, pending writes, and whether the intent changed.

For your own open PR, read the completion stamp from the description and fall back to the newest complete local verdict.
For a colleague's PR, [PR review](../../pr-review/SKILL.md) restores the last complete verdict for that repository and PR.

If the head and intent are unchanged and no writes are pending, the gate can skip the legs.
For new commits, review the diff after the stamp, excluding changes from base-branch merges. The [checkpoint rules](../references/re-review.md) require full review for missing verdicts or stamps outside current history.

An intent-only verdict can advance the stamp while the last complete code verdict preserves prior findings and posting receipts.

Retry each failed [intent-source fetch](../SKILL.md#intent-sources) once. Continue with available sources and one Important finding if an expected source remains unavailable or none establish intent.
Record a broken reference if an authenticated request confirms a missing ticket.

~~~mermaid
flowchart TD
  n6(["6. Resolved inputs"]):::start --> n7["7. Step 3 · Create run directory"]:::state
  n7 --> n8["8. Pin commit and validate cumulative history"]:::state
  n8 --> n10["10. Reuse saved intent or use collect-review-intent for PR sources. Retry failed fetches once"]
  n10 --> n10a{"10a. Expected source unavailable or usable intent missing?"}
  n10a -->|"Yes"| n10b["10b. Add one Important context finding"]
  n10b --> n9{"9. Choose review scope"}
  n10a -->|"No"| n9
  n9 -->|"Current approvals, settled IDs and unchanged inputs"| n9a["9a. Print reviewed commit and exit"]
  n9 -->|"Skip code legs, new context finding"| n9c["9c. Send context finding to verdict"]
  n9 -->|"Compare commits"| n11[["11. Prepare pinned inputs with prepare-review-context"]]:::skill
  n11 --> n11a{"11a. Any code changes in the comparison?"}
  n11a -->|"Yes or active repair review"| n12["12. Prepare inputs and prior dispositions"]
  n11a -->|"No · new context finding"| n9c
  n11a -->|"No · no new context finding"| n9b["9b. Record empty diff and close the run"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Prepare shared inputs

[Shared preparation](../references/prepare-and-dispatch.md#prepare-once) runs once per scope. GitHub reviews use CI first and run affected local tests for eligible evidence gaps. The coordinator completes shared checks before handing their outputs to reviewers.

~~~mermaid
flowchart TD
  n12(["12. Require fast checks and affected Python checks on trusted local unix-utils"]):::start --> n12a[["12a. /rate-change-risk · if no valid tier"]]:::skill
  n12a --> n12b[["12b. /proof-review · prepare checks and baselines"]]:::skill
  n12b --> n12c[["12c. /metrics-review · prepare measures and coupling"]]:::skill
  n12c --> n12d[["12d. /compare-plan-and-tests · scope if a plan exists"]]:::skill
  n12d --> n12e[["12e. /scout-review · snapshot pending Scouts"]]:::skill
  n12e --> n12g["12g. Prepare the comment-format result"]
  n12g --> n12f["12f. Pass shared inputs to dispatch"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
~~~

### Dispatch review legs

[Preparation and dispatch](../references/prepare-and-dispatch.md) lists the inputs and when each skill runs. Preparation finishes before reviewers start in parallel. One headroom check returning GO covers all legs started together.

[Review preparation](../../../internal-skills/prepare-review-context/SKILL.md), [intent collection](../../../internal-skills/collect-review-intent/SKILL.md) and [proof](../../proof-review/SKILL.md) define the shared inputs.

[Correctness](../../correctness-review/SKILL.md), [testing](../../testing-review/SKILL.md), [security](../../security-review/SKILL.md), and [docs](../../docs-review/SKILL.md) each own a separate rubric.

[Refactor](../../refactor-check/SKILL.md), [metrics](../../metrics-review/SKILL.md), [instructions](../../agents-md-review/SKILL.md), [planned tests](../../compare-plan-and-tests/SKILL.md), and [Scouts](../../scout-review/SKILL.md) use the same preparation.

~~~mermaid
flowchart TD
  n13(["13. Assign fresh specialists full review, focused verification or no-impact confirmation each round"]):::start --> n13m{"13m. Machine headroom gives GO?"}
  n13m -->|"Waits exhausted"| n13n["13n. Record held runs as failed"]
  n13m -->|"GO · parallel"| n13b[["13b. /refactor-check"]]:::skill
  n13m -->|"GO · parallel"| n13c[["13c. /correctness-review"]]:::skill
  n13m -->|"GO · parallel"| n13d[["13d. /proof-review · judge"]]:::skill
  n13m -->|"GO · parallel"| n13e[["13e. /testing-review"]]:::skill
  n13m -->|"GO · planned tasks"| n13f[["13f. /compare-plan-and-tests"]]:::skill
  n13m -->|"GO · parallel"| n13g[["13g. /security-review"]]:::skill
  n13m -->|"GO · pending Scouts"| n13h[["13h. /scout-review · judge"]]:::skill
  n13m -->|"GO · parallel"| n13i[["13i. /metrics-review · judge"]]:::skill
  n13m -->|"GO · parallel"| n13j[["13j. /docs-review"]]:::skill
  n13m -->|"GO · parallel"| n13k[["13k. /agents-md-review"]]:::skill
  n13b & n13c & n13d & n13e & n13f & n13g --> n13l["13l. Collect each result on arrival"]
  n13h & n13i & n13j & n13k & n13n --> n13l

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
~~~

### Collect results

[Collect verdict files](../SKILL.md#4-collect-the-reports) and apply the [retry rules](../references/failed-runs-and-multi-run-merge.md) to each run. Reuse the same prepared inputs on retry.

~~~mermaid
flowchart TD
  n14(["14. Each finished attempt"]):::start --> n15["15. Step 4 · Save evidence and release the worker even on failure"]
  n15 --> n15a{"15a. Usable verdict?"}
  n15a -->|"Yes"| n15f{"15f. New, changed or materially disputed claims awaiting judgment?"}
  n15a -->|"No"| n15b{"15b. First attempt?"}
  n15b -->|"Yes"| n15c{"15c. Machine headroom gives GO for retry?"}
  n15c -->|"GO"| n15h["15h. Retry this run once alongside other runs"]
  n15h --> n15
  n15c -->|"Waits exhausted"| n15d
  n15b -->|"No"| n15d["15d. Record run failure"]
  n15d --> n15e{"15e. All leg attempts finished without any usable run?"}
  n15e -->|"Yes"| n15e1["15e1. Queue one Important finding for this missing leg"]
  n15e -->|"No"| n16["16. Await every run, failure and confirmation"]
  n15e1 --> n15f
  n15f -->|"Empty or exactly covered"| n15g["15g. Record coverage and retain run identity"]
  n15f -->|"Yes, as slots open"| n15i["15i. /dispatch-and-verify-agent · fresh confirmation reviewer · agent-pinned · ∥ background"]:::skill
  n15i --> n15g
  n15g --> n16

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Merge verdicts

[Merge and verify](../references/merge-and-verify-verdict.md) the available verdict files. A lens tag identifies the review check that produced a finding. A failed merge leaves the source verdicts available and the scout tasklist pending.

[Confirmation](../references/confirmation-pass.md) retries and diagnoses failed runs before deciding whether to stop. Each confirmation agent checks findings raised by another agent.

~~~mermaid
flowchart TD
  n17(["17. All runs and independent results"]):::start --> n18{"18. Any verdict file?"}
  n18 -->|"No"| n18b
  n18 -->|"Yes"| n18a["18a. Reconcile aliases, disagreements and evidence across runs"]
  n18a --> n18b{"18b. Complete checks, rulings and specialist dispositions?"}
  n18b -->|"Yes, sources"| n19["19. Count findings before deduplication"]
  n18b -->|"Yes, empty"| n22
  n18b -->|"Gap"| n18c{"18c. Outstanding IDs resolved within retry limits?"}
  n18c -->|"Yes, recheck coverage"| n18b
  n18c -->|"No"| n18d["18d. Stop with confirmation failure and no merged verdict"]
  n19 --> n19a["19a. Merge findings · reviewer · agent-pinned · serial foreground"]:::dispatch
  n19a --> n20["20. Step 4.1 · Assemble and write merged verdict"]:::state
  n20 --> n21{"21. File, finding bodies, counts, and lens tags valid?"}
  n21 -->|"Yes"| n21a["21a. Reconcile original IDs and task outcomes"]
  n21a --> n22["22. Save review-state.py decision before selection"]:::state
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

[Selection](../SKILL.md) permits only authorized repairs. PR review and colleague runs report every finding. Standalone report-only selects only confirmed missing tests.

After a verified auto-solve merge, the [triage judge](../references/fix-judge.md) reads the verdict and proposes markers. The main agent edits only eligible headings after validation.
Record new Scouts from triage, application and fix review directly on the TaskList.

~~~mermaid
flowchart TD
  n23(["23. Confirmed findings with repair permission"]):::start --> n24{"24. Authorized auto-solve with verified merge?"}
  n24 -->|"Local fallback or standalone report-only"| n28["28. Filter required planned tests by ruling and permissions"]
  n24 -->|"Colleague, /pr-review or edits held"| n29
  n24 -->|"Yes"| n25{"25. Preflight found eligible candidates?"}
  n25 -->|"Empty or failed"| n28
  n25 -->|"Yes"| n26["26. Step 4.2 · One triage · reviewer · agent-pinned · serial background"]:::dispatch
  n26 --> n27{"27. Proposals match each eligible heading exactly once?"}
  n27 -->|"Yes"| n27a["27a. Add validated AI markers to verdict headings"]:::state
  n27 -->|"No"| n27b["27b. Retry the read-only judge once"]
  n27b --> n27c{"27c. Retry proposals valid?"}
  n27c -->|"Yes"| n27a
  n27c -->|"No"| n27d["27d. Report judge failure, keep planned-test selection"] --> n28
  n27a --> n28
  n28 --> n29["29. Verify batch permissions and optional limits of 1/3/5 by tier"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Apply and report

[/address-verdicts](../../address-verdicts/SKILL.md) takes `--marked-in <path>` or the exact required planned-test IDs on fallback. Quality-gate uses its verification result and [final commit validation](../references/shared-validation.md#final-commit) to decide whether it can publish.

[Publication](../references/unreviewed-commits-and-refresh.md) requires a direct developer run and confirmation for an open PR. For [draft-only clearance](../references/shared-validation.md#draft-pr-exception), obtain scoped authority first. Ask once for both writes on eligible interactive runs. Developer `--auto` alone confirms only ordinary auto-solve publication.

Check the local commit, PR state, and the latest review stamp before pushing. Recheck the PR head before refreshing the description and mention any local-only commits in the [report](../SKILL.md#7-close-with-a-report).

~~~mermaid
flowchart TD
  n30(["30. Selection ready"]):::start --> n31{"31. Any findings to apply?"}
  n31 -->|"Yes"| n31a["31a. /address-verdicts · group proven common causes under the saved decision"]:::skill
  n31 -->|"No"| n31b
  n31a -->|"Per-ID outcomes and independent verification"| n31b[["31b. /proof-review · validate the integrated final commit once"]]:::skill
  n31b --> n31b1["31b1. For eligible interactive draft exceptions, confirm both writes once before clearance"]:::gate
  n31b1 --> n31c{"31c. Review and repairs verified, with passing validation or authorized draft clearance for inherited failures?"}
  n31c -->|"Yes"| n32["32. Step 6.2 · Record unreviewed commits in verdict"]:::state
  n31c -->|"No"| n31d["31d. Hold publication and report unresolved work"]
  n31d --> n32
  n33["33. Step 7 · Report timing and outcomes"]
  n32 -->|"Held"| n32c
  n32 -->|"Clear"| n32a{"32a. Direct developer run with an open PR?"}
  n32a -->|"Ineligible, read-only or unattended report-only"| n32c["32c. Report pending publication or a held refresh"]
  n32a -->|"Interactive without prior confirmation"| n32b["32b. Ask to confirm push and description refresh together"]:::gate
  n32b -->|"Declined"| n32c
  n32b -->|"Confirmed"| n32d{"32d. PR open, commit and stamp current, scope and required draft status verified?"}
  n32a -->|"Scoped approval or ordinary developer auto-solve with --auto"| n32d
  n32d -->|"No"| n32c
  n32d -->|"Yes"| n32e{"32e. Pinned commit pushed, PR head matches, scope and required draft status still valid?"}
  n32e -->|"No"| n32c
  n32e -->|"Yes"| n32f["32f. Refresh the verified PR description and read it back"]:::state
  n32c --> n33
  n32f --> n33
  n33 --> n34(["34. Step 8 · Print completion marker"])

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
    policy = enforce_caller_limits(fix_policy_from_flags(args), args)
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
    checkpoint = resume_history_before_stamp_shortcuts(args, run_dir)
    review = choose_full_review_or_stamped_diff(checkpoint, reviewed_commit, base_ref, intent)

    context = None
    if not review.already_reviewed or review.open_ids:
        review = require_focused_coverage_when_open(review)
        context = call_review_common_prepare(run_dir, base_ref, review, intent)  # 11 ·
    no_code_review = shortcut_allowed_for_complete_checkpoint(review, context) # 11a ·
    if no_code_review and context_finding and context_finding.is_new:
        verdicts = collect_verdicts([], run_dir, context_finding)       # 9c ·
    elif no_code_review and review.already_reviewed:
        return print_already_reviewed(reviewed_commit)                # 9a ·
    elif no_code_review and not context.has_changes:
        require_current_approvals_checks_and_final_proof(review)
        write_intent_only_empty_diff_verdict(run_dir, reviewed_commit) # 9b ·
        publish_when_authorized(args, reviewed_commit, final_head=reviewed_commit)
        print_timing_and_findings_report(run_dir)
        return print_done_marker()
    else:
        # 12 ·
        review_inputs = prepare_shared_inputs(context, args, plan)
        runs = dispatch_review_legs(review_inputs)
        verdicts = collect_verdicts(runs, run_dir, context_finding)    # 13l ·

    merged = merge_verdicts_or_keep_sources(verdicts, run_dir, review.scope)
    # 22 ·
    if merged == CONFIRMATION_FAILED:
        return report_and_hold(merged)
    decision = verify_and_save_current_evidence(merged, verdicts)
    if decision.result in ("pending", "blocked"):
        return report_and_hold(decision)
    # 23 ·
    triage_ok = False
    # 24 ·
    if policy == "auto-solve" and merged and decision.can_review and decision.result == "fail":
        triage_ok = add_verified_triage_markers(merged, run_dir)
    elif policy == "auto-solve" and not merged:
        record_judge_skipped_after_merge_fallback()

    # 28 · Step 5
    planned = confirmed_authorized_missing_tests(policy, merged or planned_test_source(verdicts), decision)
    # 29 ·
    selection = permitted_repairs_only(policy, decision, merged if triage_ok else None, planned)
    verify_optional_batch_authority_and_shared_limit(selection, tier=review.tier)
    group_selected_ids_by_proven_common_repair_preserving_evidence(selection)
    # 30 ·
    apply_ledger = None
    final_head = reviewed_commit
    publication_blocked = not decision.passed
    # 31 ·
    if selection.has_findings and decision.result == "fail" and decision.can_review:
        # 31a · Step 6
        test_command = resolve_test_command()
        apply_ledger = address_verdicts_in_this_session(
            selection, auto=True, test_command=test_command, run_dir=run_dir,
            history=decision.record, permissions=policy, rulings=decision.evidence,
            expected_assignment=decision.expected_path, identities=decision.identity_paths,
        )
        # 31b ·
        proof = call_proof_review_for_final_commit(run_dir, apply_ledger, test_command)
        final_head = proof.commit
        publication_blocked = apply_ledger.holds_publication or not current_decision_passes()
    else:
        proof = collect_required_final_results(final_head)  # 31b ·

    scope = None
    if not publication_blocked and eligible_draft_exception_except_authority(proof, final_head):
        scope = verify_existing_scope_or_confirm_both_writes_once_if_direct_interactive(args, final_head)  # 31b1 ·
    publication_blocked |= not final_validation_or_scoped_draft_clearance(proof, final_head, scope)  # 31c ·
    if publication_blocked:
        record_publication_held(proof)  # 31d ·

    record_unreviewed_commits_in_verdict(reviewed_commit, final_head)  # 32 · Step 6.2
    if not publication_blocked:
        publish_when_authorized(args, reviewed_commit, final_head, scope)

    # 33 · Step 7
    print_timing_and_findings_report(run_dir, verdicts, apply_ledger)
    # 34 · Step 8
    print_done_marker()


def publish_when_authorized(args, reviewed_commit, final_head, scope=None):
    # 32a ·
    pr = find_open_pr_for_direct_developer_run(args)
    if not pr or args.read_only or (args.auto and args.report_only):
        return record_pending_publication()                          # 32c ·
    if not scope and not args.auto and not confirm_push_and_description(pr):  # 32b ·
        return record_pending_publication()
    if not current_pr_commit_stamp_and_required_draft_status_match(pr, final_head, scope):  # 32d ·
        return record_pending_publication()
    if not push_pinned_commit_and_confirm_pr_head(pr, final_head):     # 32e ·
        return record_pending_publication()
    if not live_pr_head_scope_and_required_draft_status_match(pr, final_head, scope):
        return record_pending_publication()
    refresh_and_read_back_description(pr, reviewed_commit, final_head) # 32f ·


# 12 ·
def prepare_shared_inputs(context, args, plan):
    require_fast_and_affected_python_checks_for_trusted_local_unix_utils(context)
    tier = accept_tier_or_call_review_risk(context)                  # 12a ·
    proof = call_proof_review_prepare(context, tier, args.ci)         # 12b ·
    metrics = call_metrics_review_prepare(context, proof)           # 12c ·
    tasks = call_sdd_test_review_prepare(context, plan) if plan else None # 12d ·
    scouts = call_scout_review_snapshot(context)                     # 12e ·
    comment_format = prepare_comment_format_result(context, args)    # 12g ·
    return shared_inputs(context, proof, metrics, tasks, scouts, comment_format) # 12f ·


# 13 ·
def dispatch_review_legs(inputs):
    with parallel_dispatch(inputs, modes=pending_round_dispatch(inputs).reviewers) as runs:
        if not machine_headroom_gives_go():                         # 13m ·
            runs.record_held_dispatch_as_failed()                    # 13n ·
            return runs
        runs.dispatch("refactor-check")                             # 13b ·
        runs.dispatch("correctness-review")                         # 13c ·
        runs.dispatch("proof-review")                               # 13d ·
        runs.dispatch("testing-review")                             # 13e ·
        if inputs.tasks and inputs.tasks.succeeded:
            runs.dispatch("compare-plan-and-tests")                         # 13f ·
        runs.dispatch("security-review")                            # 13g ·
        if inputs.scouts and inputs.scouts.count:
            runs.dispatch("scout-review")                           # 13h ·
        runs.dispatch("metrics-review")                             # 13i ·
        runs.dispatch("docs-review")                    # 13j ·
        runs.dispatch("agents-md-review")                           # 13k ·
    return runs


# 14 ·
def collect_verdicts(runs, run_dir, context_finding):
    verdicts = context_finding_source(context_finding)
    for run in as_completed_with_supplemental_sources(runs, verdicts):
        save_source_and_release_worker_if_present(verdicts, run)      # 15 · Step 4
        source = run
        if not run.has_usable_verdict:                                # 15a ·
            if run.first_attempt:                                     # 15b ·
                if machine_headroom_gives_go():                       # 15c ·
                    runs.schedule_retry_once(run)                     # 15h ·
                    continue
            record_failed_run(run_dir, run)                           # 15d ·
            if not all_attempts_terminal_without_usable_runs(run.leg): # 15e ·
                continue
            source = add_one_missing_leg_finding(verdicts, run.leg)   # 15e1 ·
        outstanding = preview_dispatch(source).judge_ids              # 15f ·
        if outstanding:
            queue_fresh_confirmation_in_released_slots(outstanding)   # 15i ·
        record_run_coverage_including_empty_batches(source)           # 15g ·
    wait_for_all_confirmations_and_record_outcomes(verdicts)           # 16 ·
    return verdicts


# 17 ·
def merge_verdicts_or_keep_sources(verdicts, run_dir, review_scope):
    # 18 ·
    confirmations = reconcile_all_results_and_disputes(verdicts)      # 18a ·
    if not all_confirmations_usable(confirmations):                    # 18b ·
        confirmations = retry_and_diagnose(confirmations)              # 18c ·
        if not all_confirmations_usable(confirmations):
            report_confirmation_failure_without_merge(confirmations) # 18d ·
            return CONFIRMATION_FAILED

    if not verdicts:                                                   # 18 ·
        return None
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
    settle_eligible_items_and_retain_pending_scouts(merged, run_dir)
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
