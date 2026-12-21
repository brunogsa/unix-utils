---
words-budget: off
lines-budget: off
---

# Brainstorm How flow

The [owning skill](../SKILL.md) defines the workflow. Update both views when it changes.

The numbered pseudo-code comments match the diagram node IDs.

## Glossary

- **Brief** - `brainstorm-how-brief.md` in the session scratchpad. It carries the interview decisions and proof into `to-plan`.

- **Deferred HOW question**. A solution or design decision left open while the team settled the problem.

- **Final-user verification** - The outcome the user can observe when the delivery succeeds.

- **Prod check after deploy** - The user's choice about verifying the delivery in production after deployment. Record yes or no on every risk tier.

- **Proof list** - Evidence the user agrees will show the delivery worked. Suggested items use the evidence catalog.

- **[Reminder]** - A tasklist entry that keeps a step visible after the conversation is summarized.

- **Scratchpad and interview-for-decisions**. The scratchpad stores working notes. The skill guides each round of questions and decides when enough is settled to end the interview.

- **Spec** - An approved specification in the current working directory. It can provide a starting point for the interview and describe how the user agreed to verify success.

- **`to-plan`**. The skill that turns the agreed approach and proof into an implementation plan.

## Flowchart

### From the settled problem to a solution and proof

```mermaid
flowchart TD
  setup["Resolve the problem and seed reminders"]:::start
  interview["Interview on the solution and agree on proof"]
  brainstormWhy(["Suggest Brainstorm Why"])

  setup -->|"Problem resolved and reminders seeded"| interview
  setup -->|"Problem still open"| brainstormWhy

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Resolve the problem and seed reminders

If there is no spec, use the settled problem in the conversation and user-linked investigation documents, tickets, or threads. An unresolved problem goes to Brainstorm Why.

```mermaid
flowchart TD

  n1(["1. Invoke /brainstorm-how with a settled problem"]):::start
  n1 --> n2{"2. How many specifications are in the current directory?"}
  n2 -->|"One"| n2a["2a. Print and use its path"]
  n2 -->|"Several"| n2b["2b. Ask the user to pick from a numbered list"]:::gate
  n2 -->|"None"| n2c{"2c. Is the problem settled in the available context?"}
  n2c -->|"No"| n2c1(["2c1. Suggest Brainstorm Why and stop"])
  n2c -->|"Yes"| n2c2["2c2. Use the settled problem and linked material"]
  subgraph reminders["3. Seed reminders before the interview so steps survive context compaction"]
    n3a["3a. Add a Reminder to interview on the solution"]:::state
    n3b["3b. Add a Reminder to settle the proof list"]:::state
    n3c["3c. Add a Reminder to offer to-plan"]:::state
    n3a --> n3b --> n3c
  end
  n2a --> n3a
  n2b --> n3a
  n2c2 --> n3a

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Interview on the solution and agree on proof

Use `interview-for-decisions` for architecture, alternatives, risks and failure modes. Include each deferred HOW question from the spec.

Use [design-checks](../../design-checks/SKILL.md) to agree on scope and recovery before closing the interview.

The interview skill records notes in the session scratchpad and decides when to close the interview.

```mermaid
flowchart TD

  n4(["4. Resolved problem and seeded reminders"]):::start
  n4 --> n5["5. Step 1 · Read code and conventions, then run the solution interview"]:::gate
  n5 --> n6["6. Receive the brief from the interviewer at close"]:::state
  n6 --> n7["7. Step 2 · Load proof-standards and read its proof catalog"]:::skill
  n7 --> n8{"8. Is any verification choice missing from the spec?"}
  n8 -->|"Yes"| n8a["8a. Ask once for missing choices and confirm proposed proof"]:::gate
  n8 -->|"No"| n9["9. Record final-user verification, the proof list, and prod-check intent in the brief"]:::state
  n8a --> n9
  n9 --> n10["10. Step 3 · Recommend to-plan and accept a free-text alternative"]:::gate
  n10 --> n11(["11. Keep session context and wait for the user's choice"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

The function names describe workflow actions. The pseudo-code does not run.

```python

def brainstorm_how():                                             # 1 ·
    specs = find_specs_in_current_directory()                     # 2 ·
    problem = None
    match len(specs):
        case 1:
            problem = print_and_use(specs[0])                     # 2a ·
        case 0:
            if not has_settled_problem():                         # 2c ·
                return suggest_brainstorm_why()                   # 2c1 ·
            problem = recover_settled_problem_and_links()         # 2c2 ·
        case _:
            problem = ask_which_spec(numbered_list(specs))        # 2b ·

    add_reminder("Interview on the solution")                     # 3a ·
    add_reminder("Settle the proof list")                          # 3b ·
    add_reminder("Offer to-plan")                                 # 3c ·
    interview_on_solution(problem)                               # 4 ·


def interview_on_solution(problem):
    # 5 · Step 1 · Use the codebase and deferred HOW questions with
    # the interview-for-decisions. Keep notes.md during the interview.
    notes = run_solution_interview(problem)
    brief = interviewer.close_and_write_brief(notes)                      # 6 ·

    catalog = load_evidence_standards()                           # 7 · Step 2 ·
    verification = read_spec_verification()
    if verification.has_missing_choices():                       # 8 ·
        # 8a · Ask only what is missing, in one call with recommended answers.
        # Suggest proof citing catalog rows and ask for prod intent on every tier.
        verification = confirm_missing_choices(verification, catalog)
    append_verification_to_brief(brief, verification)             # 9 ·

    offer_to_plan_or_free_text()                                 # 10 · Step 3 ·
    return wait_for_choice_keep_session_context()                 # 11 ·
```
