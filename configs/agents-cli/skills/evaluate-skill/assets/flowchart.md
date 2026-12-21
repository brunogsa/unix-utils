---
words-budget: off
lines-budget: off
---

# How skill evaluation works

This guide is for human readers. The numbered steps in [SKILL.md](../SKILL.md) take precedence. Search for each node ID in the pseudo-code comments to check that both views cover the same steps.

## Glossary

- **A/B comparison** means testing two variants on identical inputs without telling the judge which output came from which variant.
- **Auto mode** uses setup defaults and a fresh AI judge. Missing required inputs stop the run.
- **Baseline** means the result without the skill or with its previous version.
- **Trigger** means the client chose to use the skill in response to a request.

## Flowchart

### Choose the test

```mermaid
flowchart TD
  n1["1. Step 1 · Identify skill, client and question"]:::start --> n2{"2. Missing input without a default?"}:::gate
  n2 -->|"Yes"| n2a{"2a. Auto mode?"}:::gate
  n2a -->|"Yes"| n2a1["2a1. Report setup error"]
  n2a -->|"No"| n2b["2b. Ask the user for missing inputs"]:::gate --> n1
  n2 -->|"No"| n3{"3. Which test?"}:::gate
  n3 -->|"Selection or description"| n3a["3a. Check selection"]
  n3 -->|"Outputs or A/B"| n3b["3b. Grade or compare outputs"]
  n3a --> n4["4. Report client, model, counts, limits and evidence. Never pass missing or failed checks."]
  n3b --> n4
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Check selection

```mermaid
flowchart TD
  n5{"5. Step 1 · Claude Code available with credentials and strict sandbox?"}:::gate
  n5 -->|"No"| n5a["5a. Report unsupported client or setup failure"]
  n5 -->|"Yes"| n6["6. Prepare positive and negative queries from local transcripts"]:::state
  n6 --> n7{"7. Auto mode?"}:::gate
  n7 -->|"Yes"| n7a["7a. Reviewer · agent-pinned · serial · foreground · judge JSON"]:::dispatch
  n7 -->|"No"| n7b["7b. Run render-queries.py"]:::hook --> n7c["7c. Ask user to review and export eval_set.json"]:::gate
  n7a --> n8["8. Run run_eval.py on Sonnet and inspect failures"]:::hook
  n7c --> n8
  n8 --> n9{"9. Optimization requested and run valid?"}:::gate
  n9 -->|"No"| n9a["9a. Return trigger results or error"]
  n9 -->|"Yes"| n10["10. Run run_loop.py and check test scores for regressions"]:::hook
  n10 --> n11{"11. Has the user approved the proposal?"}:::gate
  n11 -->|"No or unattended"| n11a["11a. Return proposal with scores"]
  n11 -->|"Yes"| n12["12. Apply approved description through /skill-standards"]:::skill
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Grade or compare outputs

```mermaid
flowchart TD
  n13["13. Apply A/B rules before a blind comparison"]:::start --> n14{"14. Existing outputs?"}:::gate
  n14 -->|"No"| n14a["14a. Step 2 · Save real requests in evals.json and each case in eval_metadata.json"]:::state
  n14a --> n14b["14b. General-purpose · same model and effort · ∥ · background · run skill and baseline"]:::dispatch
  n14b --> n14c["14c. Draft assertions, save separate outputs, transcripts and timing.json per run"]:::state
  n14c --> n15{"15. Blind comparison?"}:::gate
  n14 -->|"Yes"| n15
  n15 -->|"Yes"| n15a["15a. Step 4 · Reviewer · agent-pinned · serial · foreground · save anonymous comparison.json"]:::dispatch
  n15a --> n15b["15b. Reveal variants. Reviewer · agent-pinned · serial · foreground · write analysis.json and flag noise"]:::dispatch
  n15 -->|"No"| n15c["15c. Step 3 · Reviewer · agent-pinned · ∥ · background · write each grading.json"]:::dispatch
  n15c --> n15d["15d. Reject contradictory grades. Run aggregate_benchmark.py and verify run counts"]:::hook
  n15d --> n15e{"15e. Auto mode?"}:::gate
  n15e -->|"No"| n15e1["15e1. Run generate_review.py. Require explicit review of every output in submitted feedback.json"]:::hook
  n15e -->|"Yes"| n15e2["15e2. Reviewer · agent-pinned · serial · foreground · judge style and tone"]:::dispatch
  n15e1 --> n16["16. Step 5 · Inspect transcripts and outputs, then recommend changes"]
  n15e2 --> n16
  n15b --> n16
  n16 --> n17{"17. Authorized edits? Otherwise return recommendations."}:::gate
  n17 -->|"Yes"| n17a["17a. Apply /skill-standards and repeat every case and baseline in a new iteration"]:::skill
  n17a --> n14a
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

Function names describe what the coordinating agent does.

```python
def evaluate():
    inputs = identify_target_client_and_question()  # 1 · Step 1
    while missing_required_inputs(inputs):  # 2
        if auto:  # 2a
            return setup_error()  # 2a1
        inputs = ask_user()  # 2b
    if testing_selection(inputs):  # 3
        result = check_selection()  # 3a
    else:
        result = review_outputs(inputs.existing_outputs)  # 3b
    return report_evidence_and_limits(result)  # 4

def check_selection():
    if not supported_and_isolated():  # 5 · Step 1
        return unsupported_or_failed()  # 5a
    queries = prepare_queries_from_transcripts()  # 6
    if auto:  # 7
        reviewed = judge_queries(queries)  # 7a
    else:
        editor = render_queries(queries)  # 7b
        reviewed = ask_user_for_export(editor)  # 7c
    results = run_eval_and_check_failures(reviewed)  # 8
    if not optimize or results.invalid:  # 9
        return results  # 9a
    proposal = run_loop_and_check_scores(reviewed)  # 10
    if auto or not user_approved(proposal):  # 11
        return proposal  # 11a
    return apply_with_skill_standards(proposal)  # 12

def review_outputs(existing_outputs):
    if blind:
        apply_comparison_rules()  # 13
    while True:
        if not existing_outputs:  # 14
            cases = save_real_prompts_and_case_metadata()  # 14a · Step 2
            runs = launch_pairs(cases)  # 14b
            define_checks_and_record_runs(runs)  # 14c
        if blind:  # 15
            verdict = compare_anonymously()  # 15a · Step 4
            feedback = explain_after_reveal(verdict)  # 15b
        else:
            grades = grade_runs()  # 15c · Step 3
            benchmark = aggregate_and_verify(require_consistent_grades(grades))  # 15d
            if auto:  # 15e
                feedback = judge_style_and_tone()  # 15e2
            else:
                feedback = require_all_runs_reviewed_and_submitted(benchmark)  # 15e1
        changes = recommend_changes(feedback)  # 16 · Step 5
        if authorized(changes):  # 17
            apply_and_start_new_iteration(changes)  # 17a
            existing_outputs = False
        else:
            return changes  # 17
```
