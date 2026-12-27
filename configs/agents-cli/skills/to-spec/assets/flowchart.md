---
words-budget: off
lines-budget: off
---

# To Spec flow overview

To Spec turns a completed brainstorm brief into a spec and reviews it after the user settles open questions. The [to-spec skill](../SKILL.md) defines the workflow.

Numbered pseudo-code comments match the diagram node IDs.

## Glossary

- **Acceptance criterion (AC)** describes expected behavior. The reviewer checks that each AC identifies a realistic way the behavior could fail.

- **Brainstorm brief** records the original request, decisions, and evidence. The spec writer needs the brief from `brainstorm-why`.

- **Deferred HOW entries** are design questions for `brainstorm-how`. The interview leaves these entries in their own subsection.

- **Deterministic gates** apply repeatable checks to the spec. The qualitative checklist covers judgments that need a reviewer.

- **`qualitative_pass`** defaults to yes and controls the qualitative checklist. The skill saves this setting in a JSON file in the session scratchpad.

- **Spec writer, editor, and reviewer** are separate agents. The writer produces the spec, the editor applies accepted changes, and the reviewer checks the spec and its repairs.

- **`--spec-only`** runs deterministic gates for the spec. Inspect the diagnostic on exit 2. A length check returns 2 for a document defect, which the runner reports as a finding.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  write["Ground the spec and write it"]:::start
  questions["Run first gates, then settle written questions"]
  checks["Run deterministic checks"]
  review["Review and close"]
  stopped(["Explain why the spec workflow stopped"])

  write -->|"Spec written"| questions
  write -->|"Brief missing, writer failed, or spec missing"| stopped
  questions -->|"One editor call with answers and gate misses"| checks
  checks -->|"Second gate-fix call and rerun"| checks
  checks -->|"Gates pass, start or resume review"| review
  checks -->|"Gate unavailable, or misses left after 2 gate-fix calls"| stopped
  review -->|"Authorized edit batch"| checks
  review -->|"Review held or blocked"| stopped

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Ground the spec and write it

Continue to [Settle written questions](#settle-written-questions) when the writer produces a spec.

```mermaid
flowchart TD
  n1(["1. Run /to-spec or invoke it after brainstorm-why"]):::start
  n1 --> n2["2. Step 1 · Read session context, notes, and the brainstorm-why brief"]
  n2 --> n3{"3. Brief exists in scratchpad?"}
  n3 -->|"No"| n3a(["3a. Offer brainstorm-why and stop"])
  n3 -->|"Yes"| n4{"4. Brief defines observable user success?"}
  n4 -->|"No"| n4a["4a. Load proof-standards"]:::skill
  n4a --> n4b["4b. Ask how the final user recognizes success"]:::gate
  n4b --> n4c{"4c. Only tests pass, for a non-refactor?"}
  n4c -->|"Yes"| n4c1["4c1. Re-ask once, then carry unresolved proof as an open question"]:::gate
  n4c -->|"No"| n5
  n4c1 --> n5
  n4 -->|"Yes"| n5["5. Step 2 · Ask whether to run the qualitative pass"]:::gate
  n5 --> n6["6. Store the toggle in session scratchpad"]:::state
  n6 --> n7["7. Step 3 · Dispatch spec-writer with brief, slug, and notes (agent-pinned · background · serial)"]:::dispatch
  n7 --> n8{"8. Writer errored or spec missing on disk?"}
  n8 -->|"Yes"| n8a(["8a. Report the write failure and stop"])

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
  n8b["8b. Copy the spec to scratchpad and run the first gate run"]:::hook
  n8b --> n9{"9. Open questions outside Deferred design questions?"}
  n9 -->|"Yes"| n9a["9a. Step 4 · Use interview-for-decisions to settle written questions"]:::gate
  n9a --> n9b["9b. One spec-editor call with answers and gate misses (agent-pinned · foreground · serial)"]:::dispatch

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
  n10["10. Step 5 · Read self-review rules and shared dispatch"]:::state
  n10 --> n11["11. Use check-spec-and-plan to validate the spec"]:::hook
  n11 --> n12{"12. What failed?"}
  n12 -->|"Ordinary document defect"| n12f{"12f. Two gate-fix calls already made?"}
  n12f -->|"No"| n12a["12a. Fix every miss in one spec-editor call (agent-pinned · foreground · serial)"]:::dispatch
  n12a --> n11
  n12f -->|"Yes"| n12g(["12g. Report the remaining misses to the user and stop"])
  n12 -->|"Page, section or criterion cap"| n12c["12c. Agree on milestone boundaries before ordinary repairs"]:::gate
  n12c --> n12d["12d. Keep the original locally. Check and obtain a fresh review of each split spec"]:::state
  n12 -->|"Check could not run"| n12b(["12b. Report the unavailable gate and stop without a passing verdict"])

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
  n13["13. Use /check-spec-and-plan to reserve or resume review of the public copy"]:::skill
  n13 --> n14{"14. Does the saved decision authorize this reviewer?"}:::gate
  n14 -->|"Missing evidence or blocked"| n14a(["14a. Report outstanding work and stop"])
  n14 -->|"Pending specialist"| n14b["14b. Dispatch spec-reviewer once with checks, sources and separate follow-up diff (agent-pinned · background · serial)"]:::dispatch
  n14b --> n15["15. Use /dispatch-and-verify-agents for independent rulings and current sign-off"]:::skill
  n14 -->|"Already delivered"| n15
  n15 --> n16{"16. Saved result?"}:::gate
  n16 -->|"Pending"| n14
  n16 -->|"Authorized repairs"| n16a["16a. Batch confirmed edits through spec-editor and repeat gates (agent-pinned · foreground · serial)"]:::dispatch
  n16a --> n13
  n16 -->|"Blocked or no further review"| n14a
  n16 -->|"Pass"| n17["17. Report dispositions, reasons and skipped checks"]
  n17 --> n18(["18. Step 6 · Attach private briefs, verify public copy and offer brainstorm-how"])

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
# 1 · /to-spec or invocation after brainstorm-why
def to_spec():
    # 2 · Step 1 · Use the spec format for the template and writing rules.
    # Ground from live context, notes, and the brainstorm-why brief.
    context, brief = read_existing_sources()
    if not brief.exists:                                  # 3 ·
        return offer_brainstorm_why_and_stop()             # 3a ·

    verification = brief.user_observable_success
    if not verification:                                  # 4 ·
        load_evidence_standards()                          # 4a ·
        verification = ask_user_observable_success()       # 4b ·
        if only_tests_pass_for_non_refactor(verification): # 4c ·
            # 4c1 · Leave unresolved proof for the writer's Open Questions.
            verification = reask_once_or_flag_for_writer()

    qualitative = ask_qualitative_pass()                   # 5 · Step 2
    # 6 · Store the boolean and preserve other fields in the scratchpad JSON.
    persist_qualitative_pass(qualitative)

    # 7 · Step 3 · Derive the slug from the original request. Send absolute
    # paths, plus the observable-success answer when one was needed.
    result = dispatch_spec_writer(context, brief, verification)
    if result.errored or not exists(result.path):           # 8 ·
        return report_write_failure(result)                # 8a ·

    spec = result.path
    # 8b · Save the baseline and run the first gates before the interview.
    baseline = copy_to_scratchpad(spec)
    misses = run_deterministic_gates(spec, spec_only=True).findings
    questions = read_questions_excluding_deferred_how(spec)
    if questions:                                          # 9 ·
        # 9a · Step 4 · Give recommended answers first, up to four per call.
        # For an external answer, recommend an open entry with the question
        # link, the premise, and what a contrary answer would reopen.
        answers = ask_in_batches(questions, max_per_call=4)
        if misses.misses_limit_or_cap:
            return split_and_review_specs(spec, answers)
        # 9b · One editor call carries the answers and ordinary gate misses.
        # Keep only questions the user explicitly defers.
        apply_in_one_spec_editor_call(spec, answers, misses)
        gate_fix_calls = 1
    else:
        gate_fix_calls = 0

    # 10 · Step 5 · Read self-review rules and shared dispatch.
    read_self_review_and_shared_dispatch_rules()
    gate_fix_calls = check_gates(spec, gate_fix_calls)

    while True:
        review = reserve_or_resume_public_review(spec)  # 13 ·
        if review.held:                                # 14 ·
            return report_outstanding_work(review)     # 14a ·
        if review.authorizes_specialist:
            # 14b · Bundle mandatory checks and enabled options in one call.
            evidence = prepare_follow_up_diff_in_scratchpad(review)
            dispatch_spec_reviewer_with_context(review, evidence)
        decision = confirm_and_collect_sign_off(review)  # 15 ·
        if decision.pending:                             # 16 ·
            return report_and_resume_pending_work(decision)
        if decision.authorizes_repairs:
            apply_batch_through_spec_editor(decision)   # 16a ·
            gate_fix_calls = check_gates(spec, gate_fix_calls)
            continue
        if not decision.passed:
            return report_outstanding_work(decision)
        break
    report_rulings_and_skipped_checks(review)          # 17 ·
    attach_private_briefs_and_verify_public_copy(spec)
    return offer_brainstorm_how(spec)  # 18 · Step 6


def check_gates(document, gate_fix_calls):
    while True:
        # 11 · Reuse these gates after every editor batch.
        result = run_deterministic_gates(document, spec_only=True)
        match classify_diagnostics(result):  # 12 ·
            case 0:
                return gate_fix_calls
            case 1 if result.misses_limit_or_cap:
                stop_current_review_and_split_specs(document)  # 12c · # 12d ·
            case 1 if gate_fix_calls >= 2:                # 12f ·
                return report_remaining_misses_and_stop(result)  # 12g ·
            case 1:
                apply_all_misses_in_one_spec_editor_call(result.findings)  # 12a ·
                gate_fix_calls += 1
            case 2:
                halt_with_unavailable_gate(result)  # 12b ·
```
