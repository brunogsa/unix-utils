---
words-budget: 2048
---

# To Plan flow overview

To Plan gives the existing context to a writer, settles open questions, and reviews the resulting plan. The [to-plan skill](../SKILL.md) defines the workflow.

Numbered pseudo-code comments match the diagram node IDs.

## Glossary

- **Acceptance criterion (AC)** describes expected behavior. The `traces_to_ac` toggle checks whether plan lines trace to these criteria.

- **`[Clarify]` task** tracks a question for an external party. A stated premise lets work proceed until an answer would change it.

- **Deterministic gates** return 0 for pass, 1 for a finding, or 2 when a check cannot run. Judged checks still run when the qualitative toggle is off.

- **Machine-facing sections** contain material intended for agents to consume. Their headings remain visible while their bodies are collapsed by default.

- **Plan writer, editor, and reviewer** are separate agents. The writer produces the plan, the editor applies accepted changes, and the reviewer checks the plan or its changed lines.

- **Proof list** records how the final user verifies delivery and whether verification runs after production deployment.

- **`right_sized`** enables the check that tasks fit the work. **`qualitative_pass`** defaults to yes and controls the qualitative checklist.

- **Scratchpad** holds the briefs, notes, and `sdd_<session_id>.json` with session-local toggles. SDD means spec-driven development.

- **Traceability** links plan lines to acceptance criteria. **Sizing** checks whether tasks fit the work.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  write["Ground the plan and write it"]:::start
  questions["Settle written questions"]
  checks["Run deterministic checks"]
  review["Review and close"]
  stopped(["Report why the plan review stopped"])

  write -->|"Plan written"| questions
  write -->|"Writer failed or plan missing"| stopped
  questions -->|"Questions settled, deferred, or absent"| checks
  checks -->|"Fix gate findings and rerun"| checks
  checks -->|"Gates pass, start or resume review"| review
  checks -->|"Gate unavailable"| stopped
  review -->|"After each accepted edit batch"| checks

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Ground the plan and write it

A plan can proceed from the session and briefs alone. Continue to [Settle written questions](#settle-written-questions) after the writer produces it.

```mermaid
flowchart TD
  n1(["1. Run /to-plan or invoke it after brainstorm-how"]):::start
  n1 --> n2["2. Step 1 · Ground the writer in session context, notes, optional spec, and available briefs"]
  n2 --> n3["3. Step 2 · Ask once about traceability, sizing, and qualitative review"]:::gate
  n3 --> n4["4. Store the three booleans in session scratchpad"]:::state
  n4 --> n5["5. Step 3 · Load evidence-standards and collect recorded proof and production-check intent"]:::skill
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

Both an empty list and a settled list proceed to [Run deterministic checks](#run-deterministic-checks).

```mermaid
flowchart TD
  n10{"10. Plan has Open Questions entries?"}
  n10 -->|"Yes"| n10a["10a. Step 4 · Use interview-for-decisions to settle written questions"]:::gate
  n10a --> n10b["10b. Apply answers through plan-editor and retain explicitly deferred entries (agent-pinned · foreground · serial)"]:::dispatch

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
  n11["11. Step 5 · Read self-review rules and copy the plan to scratchpad"]:::state
  n11 --> n12["12. Use check-spec-and-plan to validate the plan and optional spec"]:::hook
  n12 --> n13{"13. Runner exit code?"}
  n13 -->|"1"| n13a["13a. Fix findings through plan-editor (agent-pinned · foreground · serial)"]:::dispatch
  n13a --> n12
  n13 -->|"2 or FAIL exit=2"| n13b(["13b. Report the unavailable gate and stop without a passing verdict"])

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
  n14["14. Dispatch plan-reviewer once (agent-pinned · background · serial), with qualitative checks if selected"]:::dispatch
  n14 --> n15["15. Judge findings, apply accepted edits via plan-editor (agent-pinned · foreground · serial), and rerun gates"]:::dispatch
  n15 --> n16["16. Diff against scratchpad and dispatch plan-reviewer on changes (agent-pinned · background · serial)"]:::dispatch
  n16 --> n17["17. Apply accepted diff-review edits through plan-editor (agent-pinned · foreground · serial) and rerun gates"]:::dispatch
  n17 --> n18["18. Report all rulings, disabled checks, and the final edit batch's review status"]
  n18 --> n19(["19. Step 6 · Give the plan path and offer sdd-to-linear or something else"])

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
# 1 · /to-plan or invocation after brainstorm-how
def to_plan():
    # 2 · Step 1 · Use plan-authoring-standards for the template and writing rules.
    # Use live context and notes, plus any spec and available briefs.
    # Put gaps in Open Questions instead of filling them by inference.
    context, spec = ground_plan_from_existing_sources()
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

    questions = read_open_questions(plan)
    if questions:                                        # 10 ·
        # 10a · Step 4 · Give recommended answers first, up to four per call.
        # Recommend a Clarify task and interim premise for outside answers.
        answers = ask_in_batches(questions, max_per_call=4)
        # 10b · Carry the sources and reasoning into the editor dispatch.
        # Put decisions in the plan and keep only questions the user defers.
        apply_answers_through_plan_editor(plan, answers)

    # 11 · Step 5 · Read self-review rules and save a scratchpad baseline.
    baseline = read_rules_and_copy_to_scratchpad(plan)
    check_gates(plan)

    # 14 · Run judged checks regardless of the qualitative toggle.
    findings = dispatch_plan_reviewer(plan, spec, qualitative)
    # 15 · Judge each finding and send only accepted edits to plan-editor.
    apply_accepted_findings_and_recheck(findings)

    # 16 · Review the changed lines once, with enough context to read them.
    edits = unified_diff(baseline, plan)
    post_apply_findings = dispatch_plan_reviewer_on_diff(plan, edits)

    # 17 · This final editor batch gets gates without another review.
    apply_accepted_findings_and_recheck(post_apply_findings)
    # 18 · Give every applied or skipped ruling, its reason, disabled checks,
    # and the status of the final batch, which receives no follow-up review.
    report_findings(findings, post_apply_findings)
    return offer_sdd_to_linear_or_something_else(plan)  # 19 · Step 6


def check_gates(document):
    while True:
        # 12 · Reuse these gates after every editor batch.
        result = run_deterministic_gates(document, spec_if_available)
        match result.effective_exit_code:  # 13 · Treat FAIL exit=2 as exit 2.
            case 0:
                return
            case 1:
                apply_gate_fixes_through_plan_editor(result.findings)  # 13a ·
            case 2:
                halt_with_unavailable_gate(result)  # 13b ·
```
