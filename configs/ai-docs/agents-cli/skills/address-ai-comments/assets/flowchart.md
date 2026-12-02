---
# The diagram and pseudo-code carry the same workflow for human readers.
words-budget: 2048
---

# Address AI Comments flow

The [owning skill](../SKILL.md) defines the workflow. Update both views when it changes.

The numbered pseudo-code comments match the diagram node IDs.

## Glossary

- **`AI!`** - A requested action. Resolve it in the action pass.

- **`AI?`** - A question. Answer in its verdict finding during the batch-wide question pass.

- **`AI:`** - A note for the judge to assess before recording an outcome.

- **`--auto`** - Use setup defaults, stop when required setup has no default, and send held findings to the judge without prompting.

- **Cluster** groups related findings.

- **Held finding** - A finding with evidence against the request and no outcome yet. An interactive run waits for the developer to mark it.

- **Judge** assesses ambiguous findings.

- **Learning record** - The outcome saved by record-finding-outcome. Its receipt permits stripping the marker.

- **Outcome labels** are `APPLIED` for a committed fix, `SKIPPED` for a declined request, and `INVALID` for an invalid marker.

- **Retired flags** - `--auto-solve` and `--no-ask` stop the run before any edits. Use `--auto` for unattended sweeps.

- **Review tails** are optional read-only structure, correctness, and test-quality reviews. They compare against `BATCH_BASE_SHA`, the starting commit.

- **Run state** records setup and progress in the session scratchpad so the sweep can resume.

- **Verdict** tracks one finding per source mark.

## Flowchart

### From sweep setup to the final report

```mermaid
flowchart TD
  target{"File path or PR URL?"}:::start
  draft["Read the authenticated user's pending review and compare staged originals"]
  capture["Prepare changes and capture each human marker before a write"]
  verify["Apply the draft edit and complete outcomes after readback"]
  setup["Validate flags and persist run setup"]
  gather["Recover interrupted work and gather verdict findings"]
  resolve["Answer questions, decide actions, and strip resolved marks"]
  report["Run optional review tails and report once"]
  stopped(["Stop before editing"])

  target -->|"PR URL"| draft --> capture --> verify
  target -->|"File path"| setup
  setup -->|"Setup saved"| gather
  setup -->|"Retired flag or missing automatic target"| stopped
  gather -->|"Findings and tasklist recorded"| resolve
  resolve -->|"Outcomes, holds, and failures recorded"| report

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Validate flags and persist run setup

Interactive setup batches missing targets and the optional review toggle in one message. The toggle defaults to off. The scratchpad state records the answers and starting commit so a resumed run can recover them.

```mermaid
flowchart TD
  n1(["1. Invoke /address-ai-comments or ask to sweep AI comments"]):::start
  n1 --> n2{"2. Is a retired flag present?"}
  n2 -->|"Yes"| n2a(["2a. Stop and name --auto"])
  n2 -->|"No"| n3{"3. Step 1 · Is this an --auto run?"}
  n3 -->|"No"| n3a["3a. Ask once for missing targets and the optional review toggle"]:::gate
  n3 -->|"Yes"| n4{"4. Is a target available?"}
  n4 -->|"No"| n4a(["4a. Stop before writing and name the missing target"])
  n4 -->|"Yes, reviews off"| n5["5. Store targets and the review toggle in scratchpad run state"]:::state
  n3a --> n5
  n5 --> n6{"6. Are the review tails enabled?"}
  n6 -->|"Yes"| n6a["6a. Persist BATCH_BASE_SHA from the current Git HEAD"]:::state
  n6 -->|"No"| n7["7. Proceed with persisted setup"]
  n6a --> n7

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Recover interrupted work and gather verdict findings

The [marker lifecycle](../references/marker-lifecycle.md) defines run recovery and record ordering. Search only the target files and folders, recursively for folders. Ignore verdict files, invalidated marks, design-doc registries, and TODO or XXX comments. On resume, read the existing scratchpad state before scanning.

```mermaid
flowchart TD
  n8(["8. Persisted sweep setup"]):::start
  n8 --> n9["9. Step 2 · Load marker lifecycle and judge rules"]:::skill
  n9 --> n10["10. Recover interrupted records and marker strips before reading new marks"]:::state
  n10 --> n11{"11. Does the scan fit the main session cheaply?"}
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

The question pass covers every cluster before the action pass starts. The action pass works through clusters in order. Task metadata carries file locations and original marker text. For a duplicate, reuse its finding and act only if it still needs an outcome.

```mermaid
flowchart TD
  n16(["16. Recorded findings and complete tasklist"]):::start
  n16 --> n17{"17. Step 4 · Does any AI? question remain?"}
  n17 -->|"Yes"| n17a["17a. Answer in its finding with evidence, then close and record it"]:::state
  n17a --> n17b["17b. Strip only after the learning record exists"]:::state
  n17b --> n17
  n17 -->|"No"| n18["18. Report all answers in one message with cluster and file locations"]
  n18 --> n19{"19. Does a cluster still have an action or note to resolve?"}
  n19 -->|"Yes"| n19a{"19a. Is the finding held in interactive mode without a developer ruling?"}
  n19a -->|"Yes"| n19a1["19a1. Keep the marker and report the held finding with evidence"]
  n19a1 --> n19
  n19a -->|"No"| n19b["19b. Decide each action or note using the developer mark or judge rules"]
  n19b --> n19c["19c. Commit each applied change alone and record its outcome"]:::state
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

If a requested action proves invalid during resolution, write `INVALID (<why>)` directly above the source marker with evidence below before stripping. The invalidation remains in the source. If the record append fails, preserve the marker and include any affected pushed apply in the warning.

### Run optional review tails and report once

The [review-comment-fixes skill](../../review-comment-fixes/SKILL.md) owns the review write guard, report triage, and opt-in apply offer. A failed review leaves the other reports usable.

```mermaid
flowchart TD
  n21(["21. Resolved clusters and recorded holds or failures"]):::start
  n21 --> n22{"22. Were optional review tails enabled?"}
  n22 -->|"Yes"| n22a[["22a. Step 5 · Call /review-comment-fixes"]]:::skill
  n22a --> n22b{"22b. Did a tail violate the review mutation contract?"}
  n22b -->|"Yes"| n22b1(["22b1. Abort and report the contract violation"])
  n22b -->|"No"| n22c["22c. Collect usable findings and note any missing tail"]
  n22c --> n23["23. Step 6 · Report tasks, file locations, holds, failures, and any tail findings"]
  n22 -->|"No"| n23
  n23 --> n24(["24. Step 7 · Print the done marker with commit scope if known"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

These function names describe workflow actions. This pseudo-code is illustrative.

```python
def address_ai_comments(args):                                   # 1 ·
    if args.uses_retired_flag:                                    # 2 ·
        return stop_and_name_auto()                              # 2a ·

    if args.auto:                                                # 3 · Step 1 ·
        targets = args.targets
        if not targets:                                          # 4 ·
            return stop_before_writing("target path")            # 4a ·
        review_tails = False
    else:
        targets, review_tails = batch_missing_setup_questions(args)  # 3a ·

    state = persist_run_setup(targets, review_tails)              # 5 ·
    if review_tails:                                             # 6 ·
        state.save_batch_base_sha(git_head())                     # 6a ·
    confirm_persisted_setup(state)                               # 7 ·
    findings = gather_findings_from_persisted_setup(state)       # 8 ·
    results = resolve_clusters(findings)                         # 16 ·
    return finish_sweep(state, results)                          # 21 ·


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
    while findings.has_unanswered_questions():                   # 17 · Step 4 ·
        finding = findings.next_question()
        answers.append(answer_close_and_record(finding))         # 17a ·
        strip_if_learning_record_exists(finding)                 # 17b ·
    report_all_answers_with_locations(answers)                   # 18 ·

    while findings.has_more_actions_or_notes():                   # 19 ·
        finding = findings.next_by_cluster()
        if interactive_hold_without_developer_ruling(finding):   # 19a ·
            retain_marker_and_report_hold(finding)               # 19a1 ·
            continue

        # 19b · Record invalidation and evidence above the source mark when applicable.
        outcome = decide_using_developer_mark_or_judge(finding)
        commit_applied_change_alone_and_record_outcome(outcome)  # 19c ·
        if append_learning_record(outcome):                     # 19d ·
            strip_only_handled_marker(finding)                    # 19e ·
        else:
            retain_marker_and_report_append_failure(finding)     # 19f ·

    return commit_eligible_strips_together(findings)              # 20 ·


def finish_sweep(state, results):
    if state.review_tails:                                       # 22 ·
        # 22a · Step 5 · Review working tree against the persisted batch base.
        tails = call_review_common_tails(state.batch_base_sha)
        if tails.has_mutation_contract_violation():               # 22b ·
            return abort_and_report_violation(tails)             # 22b1 ·
        results.collect_usable_tails_and_offer_opt_in_apply(tails)  # 22c ·

    report_once(results)                                         # 23 · Step 6 ·
    print_done_marker(results.applied_commit_scope_if_known)     # 24 · Step 7 ·
```
