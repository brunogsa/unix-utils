---
words-budget: off
lines-budget: off
---

# Brainstorm Why flow

Numbered pseudo-code comments match the detail diagrams for [Brainstorm Why](../SKILL.md).

## Glossary

- **Arco and SDD**. The `arco=` setting enables the optional spec-driven development interview module (`sdd:sdd-grill`).

- **Brief**. The settled problem and observable proof saved in `brainstorm-why-brief.md`.

- **HOW**. Save solution choices for Brainstorm How.

- **Persist and Offer reminders**. Persist saves module findings and evidence. Offer then proposes `to-spec`.

- **[Reminder]**. A tasklist entry that stays available after the conversation is summarized or one skill calls another.

- **Scope decomposition**. Split the request into problems you can understand and verify independently.

- **Scratchpad and interview-for-decisions**. The scratchpad stores notes. The skill guides each round of questions until the user agrees on the success criteria.

- **`to-spec`**. The skill that turns the settled problem and success criteria into a specification.

- **WHY and WHAT**. The problem, audience, constraints, and success criteria.

## Flowchart

### From the idea to a problem brief and spec handoff

```mermaid
flowchart TD
  setup["Seed reminders and detect the optional interview module"]:::start
  interview["Interview on the problem and write the brief"]
  handoff["Hand off to the optional module or offer to-spec"]
  persist(["Persist and Offer reminders carry the handoff"])
  choice(["Wait for the developer's choice"])

  setup -->|"Idea and module choice"| interview
  interview -->|"Interview closed and brief written"| handoff
  handoff -->|"Selected interview module succeeds"| persist
  handoff -->|"to-spec offered directly or after fallback"| choice

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Seed reminders and detect the optional interview module

```mermaid
flowchart TD
  n1(["1. Invoke /brainstorm-why with an idea"]):::start
  subgraph reminders["2. Seed reminders before preflight so steps survive context compaction"]
    n2a["2a. Add a Reminder to detect the optional module"]:::state
    n2b["2b. Add a Reminder to interview on the problem"]:::state
    n2c["2c. Add a Reminder to hand off the interview"]:::state
    n2d["2d. Add a Reminder to offer to-spec"]:::state
    n2a --> n2b --> n2c --> n2d
  end
  n1 --> n2a
  n2d --> n3["3. Step 1 · Read arco from get-enabled-modules.py via its installed symlink"]:::hook
  n3 --> n4{"4. Is arco enabled?"}
  n4 -->|"Yes"| n4a["4a. Ask whether to finish with sdd:sdd-grill and accept a free-text alternative"]:::gate
  n4 -->|"No"| n5["5. Carry the module selection into the interview"]
  n4a --> n5

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Interview on the problem and write the brief

```mermaid
flowchart TD
  n6(["6. Idea and optional module selection"]):::start
  n6 --> n7["7. Step 2 · Read the codebase and run the problem interview, updating scratchpad notes"]:::gate
  n7 --> n8{"8. Does the request look decomposable?"}
  n8 -->|"Yes"| n8a["8a. Apply the scope decomposition workflow"]
  n8a --> n9{"9. Did the user or draft raise a HOW question?"}
  n8 -->|"No"| n9
  n9 -->|"Yes"| n9a["9a. Park the HOW in notes and bring the open WHY back to the interview"]:::state
  n9a --> n7
  n9 -->|"No"| n10{"10. Are the success criteria settled?"}
  n10 -->|"No"| n7
  n10 -->|"Yes"| n11["11. Load proof-standards before asking what the end user can observe"]:::skill
  n11 --> n12["12. Ask for observable proof of success"]:::gate
  n12 --> n13{"13. Is the answer only that tests pass for a non-refactor?"}
  n13 -->|"Yes"| n13a["13a. Ask again once, then park the question if still unanswered"]:::gate
  n13 -->|"No"| n14["14. Write the scratchpad brief once the interview closes"]:::state
  n13a --> n14

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Hand off to the optional module or offer to-spec

Both module reminders carry full instructions and absolute scratchpad paths.

```mermaid
flowchart TD
  n15(["15. Closed interview and scratchpad brief"]):::start
  n15 --> n16{"16. Step 3 · Did the user select sdd:sdd-grill?"}
  n16 -->|"Yes"| n16a["16a. Add a Persist Reminder for module findings and evidence"]:::state
  n16a --> n16b["16b. Add an Offer Reminder to ask about to-spec after Persist"]:::state
  n16b --> n16c["16c. Point the module to the user's AGENTS.md and skill precedence"]
  n16c --> n16d["16d. Invoke sdd:sdd-grill as the final in-skill action"]:::skill
  n16d -->|"Success"| n16e(["16e. Persist and Offer reminders carry the handoff"])
  n16d -->|"Unavailable or failed"| n16f["16f. Tell the user the module failed and explain why"]
  n16f --> n16g["16g. Run the problem interview to its close"]
  n16g --> n16h["16h. Complete the Persist Reminder before offering to-spec"]:::state
  n16 -->|"No"| n17["17. Step 4 · Offer to-spec with a free-text alternative"]:::gate
  n16h --> n17
  n17 --> n18(["18. Keep session context and wait for the user's choice"])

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
def brainstorm_why(idea):                                         # 1 ·
    add_reminder("Detect the optional module")                    # 2a ·
    add_reminder("Interview on the problem")                       # 2b ·
    add_reminder("Hand off the interview")                         # 2c ·
    add_reminder("Offer to-spec")                                 # 2d ·

    arco = read_installed_module_status()                         # 3 · Step 1 ·
    selected = False
    if arco.enabled:                                              # 4 ·
        selected = offer_module_or_free_text()                    # 4a ·
    interview = start_problem_interview(idea, selected)           # 5 ·
    brief = run_problem_interview(interview)                       # 6 ·
    return hand_off(brief, selected)                               # 15 ·


def run_problem_interview(interview):
    # 7 · Step 2 · Seed the interview-for-decisions from the idea and codebase.
    seed_problem_interview_and_notes(interview)
    while True:
        round = ask_next_problem_questions(interview)
        if round.scope_looks_decomposable:                         # 8 ·
            apply_scope_decomposition(round)                      # 8a ·
        if round.raised_how_question:                              # 9 ·
            park_how_and_return_to_why(round)                     # 9a ·
            continue
        if round.success_criteria_settled:                          # 10 ·
            break

    load_evidence_standards()                                     # 11 ·
    proof = ask_what_end_user_observes()                           # 12 ·
    if only_tests_pass_for_non_refactor(proof):                     # 13 ·
        proof = reask_once_or_park_question()                     # 13a ·
    return write_brief_once_at_close(interview, proof)             # 14 ·


def hand_off(brief, selected):
    if selected:                                                  # 16 · Step 3 ·
        add_persist_reminder_with_absolute_paths(brief)            # 16a ·
        add_offer_reminder_after_persist_with_absolute_paths()     # 16b ·
        point_to_user_instruction_precedence()                    # 16c ·
        result = invoke_sdd_grill_as_final_skill_action()          # 16d ·
        if result.succeeded:
            return handoff_to_persist_and_offer_reminders()       # 16e ·
        report_module_failure_and_cause(result)                   # 16f ·
        brief = run_problem_interview_to_close(brief)              # 16g ·
        complete_persist_reminder(brief)                          # 16h ·

    offer_to_spec_or_free_text()                                  # 17 · Step 4 ·
    return wait_for_choice_keep_session_context()                 # 18 ·
```
