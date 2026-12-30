---
words-budget: off
lines-budget: off
---

# Optional reviews of fixes

The [skill instructions](../SKILL.md) take precedence. Match diagram IDs to the numbered comments in the pseudo-code to check that both views cover every step.

## Glossary

- **`--auto`** uses the setup defaults without asking the user.
- **Judge** refers to a fresh LLM reviewer who checks findings and fixes in the calling workflow, including decisions that require no edits.
- **`selected_reviews`** lists the optional reviews the user chose for the entire set of changes.
- **Verdict** means a report that a reviewer writes without editing the source.

## Flowchart

### The caller saves independent review choices during preflight

```mermaid
flowchart TD
  n1["1. Start the outermost address workflow"]:::start
  n2{"2. Are review choices already saved?"}:::gate
  n2a["2a. Reuse the choices on resume or handoff"]
  n3["3. Explain that the judge always checks findings and fixes. Optional reviewers only report findings."]
  n4{"4. Is --auto active?"}:::gate
  n4a{"4a. Check for bugs or regressions?"}:::gate
  n4b{"4b. Check for missing tests or weak assertions?"}:::gate
  n4c{"4c. Look for simpler code that preserves behavior?"}:::gate
  n5["5. Save only Yes answers in selected_reviews"]:::state
  n6["6. Return to caller for mandatory verification through corrections"]
  n1 --> n2
  n2 -->|"Yes"| n2a --> n6
  n2 -->|"No"| n3 --> n4
  n4 -->|"Yes, default to no reviews"| n5
  n4 -->|"No, show the notice with each question"| n4a
  n4a -->|"Yes or No, default No"| n4b
  n4b -->|"Yes or No, default No"| n4c
  n4c -->|"Yes or No, default No"| n5 --> n6
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

### Selected reviewers share the same diff and return separate reports

Each skill links to its own diagram. See [review preparation](../../../skills/prepare-review-context/SKILL.md), [correctness](../../../skills/correctness-review/SKILL.md), [testing](../../../skills/testing-review/SKILL.md) and [refactoring](../../../skills/refactor-check/SKILL.md).

```mermaid
flowchart TD
  n7{"7. Did the caller save any optional reviews?"}:::start
  n7a["7a. Skip optional reports and preserve mandatory verification"]
  n8["8. Run /prepare-review-context once with the caller's range and rules for local edits"]:::skill
  n9["9. Report missing or mismatched inputs and assign distinct verdict paths"]
  n10["10. Dispatch one fresh reviewer per selection · agent-pinned · background · ∥"]:::dispatch
  n10a["10a. Run /correctness-review"]:::skill
  n10b["10b. Run /testing-review"]:::skill
  n10c["10c. Run /refactor-check"]:::skill
  n11{"11. Did any reviewer violate the report-only rules?"}:::gate
  n11a["11a. Abort the run"]
  n12["12. Confirm new candidates independently once and report duplicates, paths and gaps"]
  n13["13. For new findings in interactive runs, offer a separate /address-verdicts run"]
  n7 -->|"No"| n7a
  n7 -->|"Yes"| n8 --> n9 --> n10
  n10 -->|"correctness selected"| n10a --> n11
  n10 -->|"testing selected"| n10b --> n11
  n10 -->|"refactor selected"| n10c --> n11
  n11 -->|"Yes"| n11a
  n11 -->|"No"| n12 --> n13
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
```

## Pseudo-code

Function names describe what the coordinating agent does.

```python
def preflight(caller):  # 1
    if caller.has_saved_choices():  # 2
        selected = caller.selected_reviews  # 2a
    else:
        show_required_judge_notice()  # 3
        answers = {}
        if not caller.auto:  # 4
            answers["correctness"] = ask_about_regressions_with_notice(default=False)  # 4a
            answers["testing"] = ask_about_test_gaps_with_notice(default=False)  # 4b
            answers["refactor"] = ask_about_simplification_with_notice(default=False)  # 4c
        selected = caller.save_yes_answers(answers)  # 5
    return selected  # 6

def review_fixes(caller):
    if not caller.selected_reviews:  # 7
        return  # 7a
    context = prepare_review_context(caller.scope)  # 8
    report_input_gaps_and_assign_paths(context, caller.selected_reviews)  # 9
    skills = {
        "correctness": "correctness-review",  # 10a
        "testing": "testing-review",  # 10b
        "refactor": "refactor-check",  # 10c
    }
    results = parallel_report_only_reviews(context, [skills[key] for key in caller.selected_reviews])  # 10
    if results.violated_write_or_dispatch_rules:  # 11
        return abort_run()  # 11a
    confirm_once_and_report_single_round_with_paths_and_gaps(results)  # 12
    offer_separate_fix_run_if_interactive_and_findings_exist(results)  # 13
```
