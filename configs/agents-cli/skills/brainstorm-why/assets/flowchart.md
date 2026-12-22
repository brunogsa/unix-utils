---
words-budget: off
lines-budget: off
---

# Brainstorm Why flow

Numbered pseudo-code comments match the detail diagrams for [Brainstorm Why](../SKILL.md).

## Glossary

- **Brief**. The settled problem and observable proof saved in `brainstorm-why-brief.md`.

- **HOW**. Save solution choices for Brainstorm How.

- **[Reminder]**. A tasklist entry that stays available after the conversation is summarized or one skill calls another.

- **Scope decomposition**. Split the request into problems you can understand and verify independently.

- **Scratchpad and interview-for-decisions**. The scratchpad stores notes. The skill guides each round of questions until the user agrees on the success criteria.

- **`to-spec`**. The skill that turns the settled problem and success criteria into a specification.

- **WHY and WHAT**. The problem, audience, constraints, and success criteria.

## Flowchart

### From the idea to a problem brief and spec handoff

```mermaid
flowchart TD
  setup["Add reminders for the interview and spec offer"]:::start
  setup --> interview["Interview on the problem and write the brief"]
  interview --> handoff["Offer to-spec"]
  handoff --> choice(["Wait for the developer's choice"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Interview on the problem and write the brief

```mermaid
flowchart TD
  n1(["1. Invoke /brainstorm-why with an idea"]):::start
  n1 --> n2a["2a. Add a Reminder to interview on the problem"]:::state
  n2a --> n2b["2b. Add a Reminder to offer to-spec"]:::state
  n2b --> n3["3. Start the problem interview"]
  n3 --> n4["4. Step 1 · Read the codebase and run the problem interview, updating scratchpad notes"]:::gate
  n4 --> n5{"5. Does the request look decomposable?"}
  n5 -->|"Yes"| n5a["5a. Apply the scope decomposition workflow"]
  n5a --> n6{"6. Did the user or draft raise a HOW question?"}
  n5 -->|"No"| n6
  n6 -->|"Yes"| n6a["6a. Park the HOW in notes and bring the open WHY back to the interview"]:::state
  n6a --> n4
  n6 -->|"No"| n7{"7. Are the success criteria settled?"}
  n7 -->|"No"| n4
  n7 -->|"Yes"| n8["8. Load proof-standards before asking what the end user can observe"]:::skill
  n8 --> n9["9. Ask for observable proof of success"]:::gate
  n9 --> n10{"10. Is the answer only that tests pass for a non-refactor?"}
  n10 -->|"Yes"| n10a["10a. Ask again once, then park the question if still unanswered"]:::gate
  n10 -->|"No"| n11["11. Receive the brief from the interviewer at close"]:::state
  n10a --> n11

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Offer to-spec

```mermaid
flowchart TD
  n12(["12. Closed interview and scratchpad brief"]):::start
  n12 --> n13["13. Step 2 · Offer to-spec with a free-text alternative"]:::gate
  n13 --> n14(["14. Keep session context and wait for the user's choice"])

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
    add_reminder("Interview on the problem")                       # 2a ·
    add_reminder("Offer to-spec")                                 # 2b ·
    interview = start_problem_interview(idea)
    brief = run_problem_interview(interview)                       # 3 ·
    return hand_off(brief)                               # 12 ·


def run_problem_interview(interview):
    # 4 · Step 1 · Seed the interview-for-decisions from the idea and codebase.
    seed_problem_interview_and_notes(interview)
    while True:
        round = ask_next_problem_questions(interview)
        if round.scope_looks_decomposable:                         # 5 ·
            apply_scope_decomposition(round)                      # 5a ·
        if round.raised_how_question:                              # 6 ·
            park_how_and_return_to_why(round)                     # 6a ·
            continue
        if round.success_criteria_settled:                          # 7 ·
            break

    load_evidence_standards()                                     # 8 ·
    proof = ask_what_end_user_observes()                           # 9 ·
    if only_tests_pass_for_non_refactor(proof):                     # 10 ·
        proof = reask_once_or_park_question()                     # 10a ·
    return interview.close_and_write_brief(proof)             # 11 ·


def hand_off(brief):
    offer_to_spec_or_free_text()                                  # 13 · Step 2 ·
    return wait_for_choice_keep_session_context()                 # 14 ·
```
