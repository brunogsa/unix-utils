---
words-budget: off
lines-budget: off
---

# To Plan flow overview

To Plan gives the existing context to a writer, settles open questions, and reviews the resulting plan. The [to-plan skill](../SKILL.md) defines the workflow.

Numbered pseudo-code comments match the diagram node IDs.

## Glossary

- **Acceptance criterion (AC)** describes expected behavior. The `traces_to_ac` toggle checks whether plan lines trace to these criteria.

- **`[Clarify]` task** tracks a question for someone outside the team. Stating what the plan assumes lets work continue unless the answer changes that assumption.

- **Deterministic gates** run automatically. Inspect exit 2 diagnostics. The length check returns 2 for findings. Mandatory reviews run even without the qualitative checklist.

- **Machine-facing sections** contain instructions or data for agents. Their headings remain visible while their bodies are collapsed by default.

- **Plan writer, editor, and reviewer** are separate agents. The writer produces the plan, the editor applies accepted changes, and the reviewer checks the plan and its repairs.

- **Proof list** records how the end user checks that the change works and whether to verify it in production after deployment.

- **`right_sized`** enables the check that tasks fit the work. **`qualitative_pass`** defaults to yes and controls the qualitative checklist.

- **Scratchpad** holds the briefs, notes and `sdd_<session_id>.json` with the review settings for this session. SDD means spec-driven development.

- **Traceability** links plan lines to acceptance criteria. **Sizing** checks whether tasks fit the work.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  write["Ground the plan and write it"]:::start
  questions["Run first gates, then settle written questions"]
  checks["Run deterministic checks"]
  review["Review and close"]
  stopped(["Report why the plan review stopped"])

  write -->|"Plan written"| questions
  write -->|"Writer failed or plan missing"| stopped
  questions -->|"One editor call with answers and gate misses"| checks
  checks -->|"Second gate-fix call and rerun"| checks
  checks -->|"Gates pass, start or resume review"| review
  checks -->|"Gate unavailable, or misses left after 2 gate-fix calls"| stopped
  review -->|"Authorized edit batch"| checks
  review -->|"Review held or blocked"| stopped

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Ground the plan and write it

The writer can use the session context and briefs without a spec. Once the writer produces the plan, continue to [Settle written questions](#settle-written-questions).

```mermaid
flowchart TD
  n1(["1. Run /to-plan or invoke it after brainstorm-how"]):::start
  n1 --> n2["2. Step 1 · Ground the writer in session context, notes, optional spec, and available briefs"]
  n2 --> n3["3. Step 2 · Ask once about traceability, sizing, and qualitative review"]:::gate
  n3 --> n4["4. Store the three booleans in session scratchpad"]:::state
  n4 --> n5["5. Step 3 · Load proof-standards and collect recorded proof and production-check intent"]:::skill
  n5 --> n6{"6. Proof details missing?"}
  n6 -->|"Yes"| n6a["6a. Ask once for missing proof, final-user verification, and production-check intent"]:::gate
  n6a --> n7
  n6 -->|"No"| n7["7. Step 4 · Dispatch plan-writer with context and proof (agent-pinned · background · serial)"]:::dispatch
  n7 --> n8{"8. Writer errored or plan missing on disk?"}
  n8 -->|"Yes"| n8a(["8a. Report the write failure and stop"])
  n8 -->|"No"| n9{"9. Machine-facing section bodies collapsed with headings outside?"}
  n9 -->|"No"| n9a["9a. Fix the section layout through plan-editor (agent-pinned · foreground · serial)"]:::dispatch

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Settle written questions

Continue to [Run deterministic checks](#run-deterministic-checks) after settling the questions or if the list is empty.

```mermaid
flowchart TD
  n9b["9b. Copy the plan to scratchpad and run the first gate run"]:::hook
  n9b --> n10{"10. Plan has Open Questions entries?"}
  n10 -->|"Yes"| n10a["10a. Step 4 · Use interview-for-decisions to settle written questions"]:::gate
  n10a --> n10b["10b. One plan-editor call with answers and gate misses (agent-pinned · foreground · serial)"]:::dispatch

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Run deterministic checks

Continue to [Review and close](#review-and-close) when the gates pass.

```mermaid
flowchart TD
  n11["11. Step 5 · Read self-review rules and shared dispatch"]:::state
  n11 --> n12["12. Use check-spec-and-plan to validate the plan and optional spec"]:::hook
  n12 --> n13{"13. What failed?"}
  n13 -->|"Ordinary document defect"| n13c{"13c. Two gate-fix calls already made?"}
  n13 -->|"Page, section or criterion cap"| n13e["13e. Split by milestone before ordinary repairs and keep originals locally"]:::state
  n13e --> n13f["13f. Check each pair and obtain separate fresh spec and plan reviews"]:::gate
  n13c -->|"No"| n13a["13a. Fix every miss in one plan-editor call (agent-pinned · foreground · serial)"]:::dispatch
  n13a --> n12
  n13c -->|"Yes"| n13d(["13d. Report the remaining misses to the user and stop"])
  n13 -->|"Check could not run"| n13b(["13b. Report the unavailable gate and stop without a passing verdict"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Review and close

Return to [Run deterministic checks](#run-deterministic-checks) after each edit batch and stop if a gate cannot run.

```mermaid
flowchart TD
  n14["14. Use /check-spec-and-plan to reserve or resume review of the public copy"]:::skill
  n14 --> n15{"15. Does the saved decision authorize this reviewer?"}:::gate
  n15 -->|"Missing evidence or blocked"| n15a(["15a. Report outstanding work and stop"])
  n15 -->|"Pending specialist"| n15b["15b. Dispatch plan-reviewer once with checks, private briefs and separate diff (agent-pinned · background · serial)"]:::dispatch
  n15b --> n16["16. Use /dispatch-and-verify-agents for independent rulings and current sign-off"]:::skill
  n15 -->|"Already delivered"| n16
  n16 --> n17{"17. Saved result?"}:::gate
  n17 -->|"Pending"| n15
  n17 -->|"Authorized repairs"| n17a["17a. Batch confirmed edits through plan-editor and repeat gates (agent-pinned · foreground · serial)"]:::dispatch
  n17a --> n14
  n17 -->|"Blocked or no further review"| n15a
  n17 -->|"Pass"| n18["18. Report dispositions, reasons and skipped checks"]
  n18 --> n19(["19. Step 6 · Attach private briefs, verify public copy and offer plan-to-issue-tracker"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

The function names describe what the agent running this skill does. The pseudo-code does not run.

```python
# 1 · /to-plan or invocation after brainstorm-how
def to_plan():
    # 2 · Step 1 · Use the plan format for the template and writing rules.
    # Use live context and notes, plus any spec and available briefs.
    # Put gaps in Open Questions instead of filling them by inference.
    context, spec, briefs = ground_plan_from_existing_sources()
    # 3 · Step 2 · Ask all three questions up front, recommending defaults.
    toggles = ask_review_toggles()
    # 4 · Preserve any unrelated fields already in the scratchpad JSON.
    persist_review_booleans(toggles)
    qualitative = toggles.qualitative_pass

    # 5 · Step 3 · Reuse the spec's or brainstorm-how's recorded proof.
    load_evidence_standards()
    verification = read_recorded_proof_details(spec)
    if verification.is_incomplete():                    # 6 ·
        # 6a · Propose missing proof using the catalog. Ask missing
        # final-user and production verification details in the same call.
        verification = confirm_missing_proof_once(verification)

    # 7 · Step 4 · Derive the slug from the spec or original request.
    # Pass absolute source paths, confirmed proof, and collapsed-section rules.
    result = dispatch_plan_writer(context, spec, verification)
    if result.errored or not exists(result.path):        # 8 ·
        return report_write_failure(result)             # 8a ·
    plan = result.path
    if not machine_sections_are_collapsed(plan):          # 9 ·
        fix_layout_through_plan_editor(plan)             # 9a ·

    # 9b · Save the baseline and run the first gates before the interview.
    baseline = copy_to_scratchpad(plan)
    misses = run_deterministic_gates(plan, spec_if_available).findings
    questions = read_open_questions(plan)
    if questions:                                        # 10 ·
        # 10a · Step 4 · Give recommended answers first, up to four per call.
        # Recommend a Clarify task and interim premise for outside answers.
        answers = ask_in_batches(questions, max_per_call=4)
        if misses.misses_limit_or_cap:
            return split_and_review_pairs(plan, spec, answers)
        # 10b · One editor call carries the answers and ordinary gate misses.
        # Put decisions in the plan and keep only questions the user defers.
        apply_in_one_plan_editor_call(plan, answers, misses)
        gate_fix_calls = 1
    else:
        gate_fix_calls = 0

    # 11 · Step 5 · Read self-review rules and shared dispatch.
    read_self_review_and_shared_dispatch_rules()
    gate_fix_calls = check_gates(plan, gate_fix_calls)

    while True:
        review = reserve_or_resume_public_review(plan)  # 14 ·
        if review.held:                                # 15 ·
            return report_outstanding_work(review)     # 15a ·
        if review.authorizes_specialist:
            # 15b · Bundle mandatory checks and enabled options in one call.
            evidence = prepare_private_briefs_and_follow_up_diff_in_scratchpad(review)
            dispatch_plan_reviewer_with_context(review, evidence)
        decision = confirm_and_collect_sign_off(review)  # 16 ·
        if decision.pending:                             # 17 ·
            return report_and_resume_pending_work(decision)
        if decision.authorizes_repairs:
            apply_batch_through_plan_editor(decision)   # 17a ·
            gate_fix_calls = check_gates(plan, gate_fix_calls)
            continue
        if not decision.passed:
            return report_outstanding_work(decision)
        break
    report_rulings_and_skipped_checks(review)          # 18 ·
    attach_private_briefs_and_verify_public_copy(plan)
    return offer_plan_to_issue_tracker_or_something_else(plan)  # 19 · Step 6


def check_gates(document, gate_fix_calls):
    while True:
        # 12 · Reuse these gates after every editor batch.
        result = run_deterministic_gates(document, spec_if_available)
        match classify_diagnostics(result):  # 13 ·
            case 0:
                return gate_fix_calls
            case 1 if result.misses_limit_or_cap:
                stop_current_review_and_split_pairs(document)  # 13e · # 13f ·
            case 1 if gate_fix_calls >= 2:                # 13c ·
                return report_remaining_misses_and_stop(result)  # 13d ·
            case 1:
                apply_all_misses_in_one_plan_editor_call(result.findings)  # 13a ·
                gate_fix_calls += 1
            case 2:
                halt_with_unavailable_gate(result)  # 13b ·
```
