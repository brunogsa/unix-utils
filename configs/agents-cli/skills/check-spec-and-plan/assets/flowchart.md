---
words-budget: off
lines-budget: off
---

# Check a spec and plan

The [skill](../SKILL.md) takes precedence. The pseudo-code comments match diagram IDs.

## Glossary

**Coverage** compares the plan's assigned tests with its test design and, when supplied, the spec's acceptance criteria.

**Review toggles** record which optional checks the human selected.

## Flowchart

```mermaid
flowchart TD
  n1(["1. Extract public copies"]):::start --> n2{"2. Which operation?"}:::gate
  n2 -->|Coverage| n2a["2a. Check test distribution and supplied criteria"]
  n2 -->|Criteria| n2b["2b. Compare planned tests against the spec"]
  n2 -->|Review| n3["3. Run mandatory gates and read saved settings"]:::hook
  n3 --> n4{"4. Gates pass?"}:::gate
  n4 -->|No| n4a["4a. Route authorized fixes and rerun gates or report the blocker"]
  n4a -->|Edited| n3
  n4 -->|Yes| n5["5. Use /dispatch-and-verify-agents to reserve or resume the saved round"]:::skill
  n5 --> n6{"6. Context, digest, decision and missing role match?"}:::gate
  n6 -->|Yes| n6a["6a. Bundle mandatory and enabled checks for spec-reviewer or plan-reviewer (agent-pinned · background · serial)"]:::dispatch
  n6 -->|"Delivered"| n7["7. Collect independent rulings, checks and remaining approvals"]:::state
  n6a --> n7
  n7 -->|"Authorized repairs"| n7a["7a. Batch confirmed repairs for the document editor (agent-pinned · foreground · serial)"]:::dispatch
  n7a --> n3
  n7 -->|"Missing sign-off"| n6
  n7 -->|"Document conflict"| n7b["7b. Ask the user before editing"]:::gate
  n7b --> n8
  n7 -->|"Pass or stop"| n8(["8. Report decision, outstanding work and skipped checks"])
  n6 -->|"Invalid or blocked"| n8
  n2a --> n8
  n2b --> n8
  n4a -->|Stopped| n8

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

The function names describe the caller's actions.

```python
def check_documents(paths, operation):
    copies = extract_public_copies(paths)                  # 1 ·
    if operation == "coverage":                           # 2 ·
        return report(check_distribution(copies))         # 2a ·
    if operation == "check-ac-coverage":
        return report(check_criteria(copies))             # 2b ·
    while True:
        gates = validate_public_copies_and_load_settings(paths)  # 3 ·
        if not gates.passed:                              # 4 ·
            if route_gate_repairs_if_allowed(gates):      # 4a ·
                continue
            return report(gates)
        review = reserve_or_resume_review(gates)           # 5 ·
        while review.valid:                               # 6 ·
            if review.authorizes_specialist:
                evidence = prepare_neutral_scratch_paths_for_briefs_and_follow_up_diff(review)
                dispatch_once_with_all_applicable_checks(review, evidence)  # 6a ·
            review = collect_rulings_and_approvals(review) # 7 ·
            if review.conflict:
                return ask_before_editing(review)         # 7b ·
            if review.authorizes_repairs:
                batch_through_editor(review)              # 7a ·
                break
            if not review.pending:
                return report(review)                     # 8 ·
        else:
            return report(review)
```
