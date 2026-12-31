---
# The diagram and pseudo-code carry the same workflow for human readers.
words-budget: off
lines-budget: off
---

# Address AI comments

The [owning skill](../SKILL.md) defines the workflow. Update both views when it changes.

The numbered pseudo-code comments match the diagram node IDs.

## Glossary

- **`--auto`** uses setup defaults and sends held findings to the judge without prompting.

- **Cluster** groups related findings.

- **Held finding** awaits a decision. Its marker stays in place.

- **Judge** refers to a fresh read-only LLM reviewer who checks the evidence for each finding, answer and fix.

- **Learning record** stores the outcome. Its receipt permits stripping the marker.

- **Markers** request action with `AI!`, ask a question with `AI?` or add a note with `AI:`.

- **Optional reviews** check for regressions, missing tests or simpler code. Each defaults to No.

- **Run state** saves progress, the selected reviews and their starting commit in the session scratchpad.

## Flowchart

### Workflow overview

```mermaid
flowchart TD
  target{"File path or PR URL?"}:::start
  draft["Check pending review markers without offering local reviews"]
  setup["Check flags and save the run settings"]
  gather["Recover interrupted work and gather verdict findings"]
  resolve["Answer questions, decide actions, and strip resolved marks"]
  report["Run selected reviews and report once"]
  stopped(["Stop before editing"])

  target -->|"PR URL"| draft
  target -->|"File path"| setup
  setup -->|"Setup saved"| gather
  setup -->|"Retired flag or missing automatic target"| stopped
  gather -->|"Findings and tasklist recorded"| resolve
  resolve -->|"Outcomes, holds, and failures recorded"| report

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Check flags and save the run settings

Use [Review choices](../../../internal-skills/review-fix-diff/SKILL.md) for the user-facing questions. The required judge also checks answers that need no edit.

```mermaid
flowchart TD
  n1(["1. Invoke /address-ai-comments or ask to sweep AI comments"]):::start
  n1 --> n2{"2. Is a retired flag present?"}
  n2 -->|"Yes"| n2a(["2a. Stop and name --auto"])
  n2 -->|"No"| n3["3. Explain that the judge checks every finding even if the user skips all optional reviews"]
  n3 --> n4{"4. Target supplied?"}
  n4 -->|"No, --auto"| n4a(["4a. Stop before writing and name the missing target"])
  n4 -->|"No, interactive"| n4b["4b. Ask for paths or a PR URL"]:::gate
  n4b --> n4
  n4 -->|"PR URL"| n4c(["4c. Check pending review markers without offering local reviews"])
  n4 -->|"Paths"| n5{"5. Step 1 · Interactive local run?"}
  n5 -->|"Yes"| n5a["5a. Offer correctness, testing and refactor separately, each defaulting to No"]:::gate
  n5 -->|"No, select none"| n6["6. Store targets and selected_reviews in scratchpad run state"]:::state
  n5a --> n6
  n6 -->|"Any selected"| n6a["6a. Persist BATCH_BASE_SHA and pre-existing changes before edits"]:::state
  n6 -->|"None"| n7["7. Continue with the saved settings"]
  n6a --> n7

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Check pending review markers without offering local reviews

```mermaid
flowchart TD
  n4c1["4c1. Read the authenticated user's draft with the pending-pr-review helper"]:::skill
  n4c1 --> n4c2["4c2. Match staged originals, recover pending records and prepare precise operations"]
  n4c2 --> n4c3["4c3. Review each exact plan with reviewer · agent-pinned · serial · foreground"]:::dispatch
  n4c3 -->|"Independently confirmed, authorized repair"| n4c2
  n4c3 -->|"Pass or hold"| n4c4["4c4. Hold unsupported operations and capture each plan with /record-learning"]:::skill
  n4c4 -->|"Capture succeeded"| n4c5["4c5. Apply supported edits in safe order through the pending-pr-review helper"]:::skill
  n4c5 -->|"Concurrent change"| n4c2
  n4c5 -->|"Readback verified"| n4c6["4c6. Complete verified outcomes and report remaining markers without submitting"]:::state
  n4c4 -->|"Capture failed"| n4c7(["4c7. Stop before writing"])

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
```

### Recover interrupted work and gather verdict findings

The [marker lifecycle](../references/marker-lifecycle.md) defines recovery and record ordering. On resume, read the scratchpad state before scanning.

Search only the targets, including subdirectories of selected folders. Ignore verdict files, invalidated marks, design-doc registries and TODO or XXX comments.

```mermaid
flowchart TD
  n8(["8. Start with the saved settings"]):::start
  n8 --> n9["9. Step 2 · Load marker lifecycle and judge rules"]:::skill
  n9 --> n10["10. Recover interrupted records and marker strips before reading new marks"]:::state
  n10 --> n11{"11. Does the main session have enough context for the scan?"}
  n11 -->|"Yes"| n11a["11a. Locate AI marks and classify each with its surrounding context"]
  n11 -->|"No, optionally delegate"| n11b[["11b. Dispatch general-purpose per subdirectory · haiku · low · background · ∥"]]:::dispatch
  n11a --> n12["12. Group all hits by theme and append classifications to run state as found"]:::state
  n11b --> n12
  n12 --> n13["13. Reuse earlier findings or write one verdict finding per new mark"]:::state
  n13 --> n14["14. Step 3 · Add one task per cluster before execution"]:::state
  n14 --> n15["15. Proceed with all tasks and findings recorded"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Answer questions, decide actions, and strip resolved marks

Answer questions across all clusters before processing actions one cluster at a time. Task metadata contains file locations and original marker text.

Reuse existing findings for duplicates. Act only on findings without an outcome.

```mermaid
flowchart TD
  n16(["16. Recorded findings and complete tasklist"]):::start
  n16 --> n17{"17. Step 4 · Does any AI? question remain?"}
  n17 -->|"Yes"| n17a["17a. Recheck all proposed answers with reviewer · agent-pinned · serial · foreground"]:::dispatch
  n17a -->|"Confirmed repair permitted"| n17a
  n17a -->|"Pass or hold"| n17b["17b. Close supported answers, record them, then strip. Keep unresolved marks"]:::state
  n17b --> n18["18. Report all answers and gaps with cluster and file locations"]
  n17 -->|"No"| n18
  n18 --> n19{"19. Does a cluster still have an action or note to resolve?"}
  n19 -->|"Yes"| n19a["19a. Prepare decisions and actual changes using developer marks and hold rules"]
  n19a --> n19b["19b. Review the cluster and diff with reviewer · agent-pinned · serial · foreground"]:::dispatch
  n19b -->|"Confirmed repair permitted"| n19a
  n19b -->|"Held or unsupported"| n19b1["19b1. Keep the marker and report the reason"] --> n19
  n19b -->|"Supported"| n19c["19c. Commit each applied change alone and record its outcome"]:::state
  n19c --> n19d["19d. Append the learning record for the closed finding"]:::state
  n19d -->|"Append succeeds"| n19e["19e. Strip only the handled marker line"]:::state
  n19d -->|"Append fails"| n19f["19f. Retain the marker and report the failed append"]
  n19e --> n19
  n19f --> n19
  n19 -->|"No"| n20["20. Commit eligible marker strips together after the last apply commit"]:::state

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

If a requested action proves invalid, write `INVALID (<why>)` directly above the marker with evidence below. Keep the invalidation in the source when removing the marker.

If the record append fails, keep the marker. If you already pushed the fix, name the file and finding in the warning.

### Run selected reviews and report once

Follow [review-fix-diff](../../../internal-skills/review-fix-diff/SKILL.md) to enforce the write restrictions, check the reports and offer to fix findings with the user's consent. If a review fails, use the other reports.

```mermaid
flowchart TD
  n21(["21. Resolved clusters and recorded holds or failures"]):::start
  n21 --> n22{"22. Did files change and is selected_reviews nonempty?"}
  n22 -->|"Yes"| n22a[["22a. Step 5 · Follow the linked review steps with selected_reviews and the saved base"]]:::skill
  n22a --> n22b{"22b. Did a reviewer change protected files?"}
  n22b -->|"Yes"| n22b1(["22b1. Abort and report the contract violation"])
  n22b -->|"No"| n22c["22c. Collect usable findings and note failed reviews"]
  n22c --> n23["23. Step 6 · Report tasks, file locations, holds, failures, and selected review results"]
  n22 -->|"No"| n23

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

The function names illustrate each step of the workflow.

```python
def address_ai_comments(args):                                   # 1 ·
    if args.uses_retired_flag:                                    # 2 ·
        return stop_and_name_auto()                              # 2a ·

    announce_mandatory_judge()                                    # 3 ·
    targets = args.targets                                        # 4 ·
    if not targets and args.auto:
        return stop_before_writing("target path or PR URL")         # 4a ·
    if not targets:
        targets = ask_for_paths_or_pr_url()                       # 4b ·
    if is_pr_url(targets):
        return check_pending_review(targets)                      # 4c ·
    selected_reviews = []                                         # 5 · Step 1
    if not args.auto:
        selected_reviews = ask_separately_with_default_no()        # 5a ·
    state = persist_run_setup(targets, selected_reviews)           # 6 ·
    if selected_reviews:
        state.save_batch_base_and_existing_changes()               # 6a ·
    confirm_persisted_setup(state)                                # 7 ·
    findings = gather_findings_from_persisted_setup(state)         # 8 ·
    results = resolve_clusters(findings)                           # 16 ·
    return finish_sweep(state, results)                            # 21 ·


def check_pending_review(url):
    draft = read_authenticated_draft(url)                         # 4c1 ·
    while True:
        plans = recover_and_prepare_operations(draft)             # 4c2 ·
        judgments = independently_confirm_and_recheck_permitted_plan_repairs(plans)  # 4c3 ·
        if not hold_unsupported_and_capture(plans, judgments):    # 4c4 ·
            return stop_before_writing("capture failed")          # 4c7 ·
        draft = apply_supported_operations_and_read_back(plans)   # 4c5 ·
        if not draft.concurrent_change:
            return complete_verified_results_and_report(draft)   # 4c6 ·


def gather_findings_from_persisted_setup(state):
    lifecycle, judge = load_marker_rules()                       # 9 · Step 2 ·
    recover_interrupted_record_appends_and_strips(lifecycle)     # 10 ·
    if scan_fits_main_session():                                 # 11 ·
        hits = locate_and_classify_with_context(state.targets)   # 11a ·
    else:
        # Optional. Main owns clustering and all cross-reference judgment.
        hits = delegate_mechanical_locate_and_classify(state.targets)  # 11b ·

    clusters = group_by_theme_and_append_to_state(hits, state)   # 12 ·
    findings = reuse_or_write_verdict_findings(clusters)          # 13 ·
    add_task_per_cluster(clusters)                               # 14 · Step 3 ·
    return recorded_cluster_findings(findings)                   # 15 ·


def resolve_clusters(findings):
    answers = []
    if findings.has_unanswered_questions():                       # 17 · Step 4
        rulings = confirm_and_recheck_authorized_answer_repairs(findings.questions)  # 17a ·
        answers = record_supported_answers_then_strip(rulings)    # 17b ·
    report_answers_and_gaps_with_locations(answers)               # 18 ·

    for cluster in findings.action_and_note_clusters():           # 19 ·
        changes = prepare_decisions_and_changes(cluster)          # 19a ·
        rulings = confirm_and_recheck_permitted_changes_with_fresh_reviewers(changes)          # 19b ·
        for finding, outcome in rulings:
            if outcome.held_or_unsupported:
                retain_marker_and_report_hold(finding)           # 19b1 ·
                continue
            commit_applied_change_alone_and_record_outcome(outcome)  # 19c ·
            if append_learning_record(outcome):                  # 19d ·
                strip_only_handled_marker(finding)               # 19e ·
            else:
                retain_marker_and_report_append_failure(finding)  # 19f ·

    return commit_eligible_strips_together(findings)              # 20 ·


def finish_sweep(state, results):
    if results.files_changed and state.selected_reviews:           # 22 ·
        reviews = review_fix_diff(state.batch_base_sha, state.selected_reviews)  # 22a · Step 5
        if reviews.has_mutation_contract_violation():             # 22b ·
            return abort_and_report_violation(reviews)            # 22b1 ·
        results.collect_reports_and_offer_opt_in_apply(reviews)  # 22c ·

    report_once(results)                                         # 23 · Step 6
```
