---
words-budget: off
lines-budget: off
---

# Create a verification skill

This diagram shows how to turn a working app into a repeatable verification procedure. Follow the numbered steps in [SKILL.md](../SKILL.md) if the two disagree. Each pseudo-code comment identifies a diagram node so reviewers can check that both views cover the same steps.

## Glossary

- **Doctor** checks that the next action will reach the intended, usable instance without changing it.
- **Feature map** lists what a user can do, how to reach each feature and how to tell if it worked.
- **`--auto`** uses setup defaults and AI judgment. A missing required default stops setup.

## Flowchart

```mermaid
flowchart TD
  n1["1. Invoke create-verification-skill for a project"]:::start --> n2["2. Step 1 · Find interfaces, commands, fixtures, evidence and isolation"]
  n2 --> n3{"3. Missing choices?"}:::gate
  n3 -->|"Ask the user"| n3a["3a. Ask only what the repo cannot answer"]:::gate
  n3 -->|"--auto"| n3b["3b. Accept setup defaults and use AI judgment for other choices"]
  n3a --> n4
  n3b --> n4
  n3 -->|"No"| n4{"4. Setup complete, checkout usable and run isolated?"}:::gate
  n4 -->|"No"| n4a["4a. Report the blocker and clean up temporary state"]
  n4 -->|"Yes"| n5["5. Step 2 · Apply /skill-standards and resolve the project or trial destination"]:::skill
  n5 -->|"Unsafe destination"| n4a
  n5 -->|"Safe"| n6["6. Apply /proof-standards to the evidence recipe"]:::skill
  n6 --> n7["7. Write launch, doctor, drive, evidence, cleanup and helper instructions"]:::state
  n7 --> n8["8. Step 3 · Index the features and map each user path to observable results"]:::state
  n8 --> n9["9. Step 4 · Launch, check readiness and exercise one feature across its entry points"]
  n9 --> n10["10. Capture evidence, clean up every attempt and reopen the artifacts"]:::state
  n10 --> n11{"11. Complete feature verified?"}:::gate
  n11 -->|"Recipe error. Correct and retry"| n7
  n11 -->|"Blocked or app failed"| n11a["11a. Keep the draft and report failures and coverage gaps"]
  n11 -->|"Yes"| n12["12. Step 5 · Report invocation, results, evidence, gaps and when to refresh the map"]

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

The function names describe what the coordinating agent does.

```python
def create_verification_skill(project, auto):                         # 1
    setup = inspect_interfaces_commands_fixtures_and_isolation(project)  # 2 · Step 1
    if setup.has_open_choices:                                       # 3
        if auto:
            apply_defaults_and_judge_other_choices(setup)             # 3b
        else:
            ask_about_missing_choices(setup)                          # 3a
    if not ready_and_isolated(setup):                                 # 4
        return clean_up_and_report_blocker()                          # 4a
    destination = apply_skill_standards_and_resolve_destination(setup) # 5 · Step 2
    if not destination.safe:
        return clean_up_and_report_blocker()                          # 4a
    evidence = apply_proof_standards(setup)                           # 6
    while True:
        write_or_correct_recipe(destination, setup, evidence)         # 7
        index_features_and_map_user_paths(destination)                # 8 · Step 3
        result = run_one_feature_with_readiness_check(destination)    # 9 · Step 4
        capture_clean_up_and_reopen_evidence(result)                  # 10
        if result.verified:                                           # 11
            break
        if not result.recipe_error:
            return report_draft_and_gaps(result)                      # 11a
    report_invocation_results_gaps_and_maintenance(result)             # 12 · Step 5
```
