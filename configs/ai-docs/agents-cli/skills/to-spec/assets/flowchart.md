---
words-budget: 2048
---

# To Spec flow overview

To Spec turns a completed brainstorm brief into a spec and reviews it after the user settles open questions. The [to-spec skill](../SKILL.md) defines the workflow.

Numbered pseudo-code comments match the diagram node IDs.

## Glossary

- **Acceptance criterion (AC)** describes expected behavior. The reviewer checks whether each AC contains a grounded failure mode.

- **Brainstorm brief** records the original request, decisions, and evidence. The spec writer needs the brief from `brainstorm-why`.

- **Deferred HOW entries** are design questions owned by `brainstorm-how`. The interview leaves these entries in their own subsection.

- **Deterministic gates** apply repeatable checks to the spec. The qualitative checklist covers judgments that need a reviewer.

- **`qualitative_pass`** defaults to yes and controls the qualitative checklist. The toggle lives in session scratchpad JSON.

- **`sdd-grill`** is an optional brainstorm check. SDD means spec-driven development. An absent checklist still permits dispatch.

- **Spec writer, editor, and reviewer** are separate agents. The writer produces the spec, the editor applies accepted changes, and the reviewer checks the spec or its changed lines.

- **`--spec-only`** runs deterministic gates for the spec. Exit 0 passes, 1 reports findings, and 2 means a check cannot run.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  write["Ground the spec and write it"]:::start
  questions["Settle written questions"]
  checks["Run deterministic checks"]
  review["Review and close"]
  stopped(["Explain why the spec workflow stopped"])

  write -->|"Spec written"| questions
  write -->|"Brief missing, writer failed, or spec missing"| stopped
  questions -->|"Questions settled, deferred, or absent"| checks
  checks -->|"Fix gate findings and rerun"| checks
  checks -->|"Gates pass, start or resume review"| review
  checks -->|"Gate unavailable"| stopped
  review -->|"After each accepted edit batch"| checks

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
  n4 -->|"No"| n4a["4a. Load evidence-standards"]:::skill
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

Both an empty list and a settled list proceed to [Run deterministic checks](#run-deterministic-checks).

```mermaid
flowchart TD
  n9{"9. Open questions outside Deferred to brainstorm-how?"}
  n9 -->|"Yes"| n9a["9a. Step 4 · Use interview-for-decisions to settle written questions"]:::gate
  n9a --> n9b["9b. Apply answers through spec-editor and retain explicitly deferred entries (agent-pinned · foreground · serial)"]:::dispatch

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
  n10["10. Step 5 · Read self-review rules and copy the spec to scratchpad"]:::state
  n10 --> n11["11. Use check-spec-and-plan to validate the spec"]:::hook
  n11 --> n12{"12. Runner exit code?"}
  n12 -->|"1"| n12a["12a. Fix findings through spec-editor (agent-pinned · foreground · serial)"]:::dispatch
  n12a --> n11
  n12 -->|"1, section limit or criterion cap"| n12c{"12c. Limits already reorganized once?"}
  n12c -->|"No"| n12d["12d. Reorganize once through spec-editor, ranking each list before the cut (agent-pinned · foreground · serial)"]:::dispatch
  n12d --> n11
  n12c -->|"Yes"| n12e(["12e. Propose independently shippable specs and ask before splitting"]):::gate
  n12 -->|"2 or FAIL exit=2"| n12b(["12b. Report the unavailable gate and stop without a passing verdict"])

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
  n13["13. Dispatch spec-reviewer once (agent-pinned · background · serial), with qualitative checks if selected"]:::dispatch
  n13 --> n14["14. Judge findings, apply accepted edits via spec-editor (agent-pinned · foreground · serial), and rerun gates"]:::dispatch
  n14 --> n15["15. Diff against scratchpad and dispatch spec-reviewer on changes (agent-pinned · background · serial)"]:::dispatch
  n15 --> n16["16. Apply accepted diff-review edits through spec-editor (agent-pinned · foreground · serial) and rerun gates"]:::dispatch
  n16 --> n17["17. Report all rulings, disabled checks, and the final edit batch's review status"]
  n17 --> n18(["18. Step 6 · Give the spec path and offer brainstorm-how"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

Function names represent orchestrator actions and serve as non-runnable examples.

```python
# 1 · /to-spec or invocation after brainstorm-why
def to_spec():
    # 2 · Step 1 · Use spec-authoring-standards for the template and writing rules.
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
    # An absent sdd-grill section still permits dispatch.
    result = dispatch_spec_writer(context, brief, verification)
    if result.errored or not exists(result.path):           # 8 ·
        return report_write_failure(result)                # 8a ·

    spec = result.path
    questions = read_questions_excluding_deferred_how(spec)
    if questions:                                          # 9 ·
        # 9a · Step 4 · Give recommended answers first, up to four per call.
        # For an external answer, recommend an open entry with the question
        # link, the premise, and what a contrary answer would reopen.
        answers = ask_in_batches(questions, max_per_call=4)
        # 9b · Pass sources and reasoning to the editor. Settle each answer
        # in the spec and keep only questions the user explicitly defers.
        apply_answers_through_spec_editor(spec, answers)

    # 10 · Step 5 · Read self-review rules and save a scratchpad baseline.
    baseline = read_rules_and_copy_to_scratchpad(spec)
    check_gates(spec)

    # 13 · Run judged checks regardless of the qualitative toggle.
    findings = dispatch_spec_reviewer(spec, qualitative)
    # 14 · Judge each finding and send only accepted edits to spec-editor.
    apply_accepted_findings_and_recheck(findings)

    # 15 · Review the changed lines once, with enough context to read them.
    edits = unified_diff(baseline, spec)
    post_apply_findings = dispatch_spec_reviewer_on_diff(spec, edits)

    # 16 · This final editor batch gets gates without another review.
    apply_accepted_findings_and_recheck(post_apply_findings)
    # 17 · Give every applied or skipped ruling, its reason, disabled checks,
    # and the status of the final batch, which receives no follow-up review.
    report_findings(findings, post_apply_findings)
    return offer_brainstorm_how(spec)  # 18 · Step 6


def check_gates(document):
    reorganized = False
    while True:
        # 11 · Reuse these gates after every editor batch.
        result = run_deterministic_gates(document, spec_only=True)
        match result.effective_exit_code:  # 12 · Treat FAIL exit=2 as exit 2.
            case 0:
                return
            case 1 if result.misses_limit_or_cap:
                if reorganized:                        # 12c ·
                    return propose_split_and_ask_user()  # 12e ·
                reorganize_once_through_spec_editor()  # 12d ·
                reorganized = True
            case 1:
                apply_gate_fixes_through_spec_editor(result.findings)  # 12a ·
            case 2:
                halt_with_unavailable_gate(result)  # 12b ·
```
