---
words-budget: off
lines-budget: off
---

# Tech Doc Review flowchart

The [skill instructions](../SKILL.md) define the workflow. Numbered pseudo-code comments match diagram nodes.

## Glossary

- **Baseline** is the previous report on the same contract.

- **Check incomplete** means at least one checklist verdict is missing.

- **Checklist reviewer** independently compares the contract and draft against 19 criteria.

- **CWD** is the current working directory, where reports are written.

- **OpenAPI** describes HTTP interfaces. **AsyncAPI** describes event-driven interfaces.

- **PT-BR** means Brazilian Portuguese.

- **Report checker exits** are 0 for pass, 1 for excessive length, 2 for invalid structure, and 3 for an invalid path.

- **Severity tiers**, highest first, are **Bloqueia**, **Gera dúvida**, and **Boa prática**. Keep Bloqueia findings regardless of length.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  sources["Read and validate sources"]:::start
  draft["Reconcile the baseline and draft the report"]
  share["Check the report and share the result"]
  stopped(["Stop without a report"])

  sources -->|"Authorized retry or replacement"| sources
  sources -->|"Sources accepted and findings tiered"| draft
  sources -->|"Engineer aborts"| stopped
  draft -->|"Baseline is a different contract"| stopped
  draft -->|"Draft ready for independent checklist check"| share

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Read and validate sources

Read Slack and Drive without writing. The engineer decides what leaves the machine.

If you cannot count the tabs in the exported spreadsheet, ask the engineer to confirm the count. Report manual counts and any YAML checks you could not run.

```mermaid
flowchart TD

  n1(["1. Engineer requests a technical contract review"]):::start --> n2["2. Step 1 · Load Drive and Slack read tools"]:::skill
  n2 --> n3["3. Read contract, comments, thread, reference contract, and baseline"]
  n3 --> n4{"4. Step 2 · Every source read whole and parsed?"}
  n4 -->|"No"| n4a["4a. Explain the source failure and ask how to proceed"]:::gate
  n4a -->|"Authorized retry or replacement"| n3
  n4a -->|"Abort"| n4b(["4b. Stop without a report"])
  n4a -->|"Engineer drops the only failing source, the reference"| n5
  n4 -->|"Yes"| n5["5. Step 3 · Save fetched text to scratchpad"]:::state
  n5 --> n6{"6. Step 4 · Any operation goal unclear?"}
  n6 -->|"Yes"| n6a["6a. Ask in one batch and treat unanswered goals as generic consumers"]:::gate
  n6 -->|"No"| n7["7. Step 5 · Review checklist, cluster, tier by goal, and tag findings"]
  n6a --> n7

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

### Reconcile the baseline and draft the report

```mermaid
flowchart TD

  n8{"8. Step 6 · Baseline supplied?"}
  n8 -->|"Yes"| n8a{"8a. Source line differs?"}
  n8a -->|"Yes"| n8a1["8a1. Ask whether this is a new version of the same contract"]:::gate
  n8a1 -->|"Different doc"| n8a1a(["8a1a. Stop without a report"])
  n8a -->|"No"| n8b["8b. Recheck baseline findings and mark resolved or recurring"]
  n8a1 -->|"Same contract"| n8b
  n8 -->|"No"| n9["9. Step 7 · Write a new PT-BR report from the template"]:::state
  n8b --> n9
  n9 --> n10["10. Step 8 · Run check-report.py on the draft"]:::hook
  n10 --> n11{"11. Report check result?"}
  n11 -->|"1 and lower tiers remain"| n11a["11a. Cut and record the lowest finding of the lowest tier"]:::state
  n11a --> n10
  n11 -->|"2"| n11b["11b. Fix report shape"]:::state
  n11b --> n10
  n11 -->|"3"| n11c["11c. Correct report path"]
  n11c --> n10
  n11 -->|"1 and only Bloqueia remains"| n11d["11d. Keep findings and relay word count"]
  n11 -->|"0"| n12["12. Continue to the independent checklist check"]
  n11d --> n12

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

### Check the report and share the result

Give the checker the saved inputs, report, checklist, previous report, findings removed for length and items that do not apply.

```mermaid
flowchart TD

  n13["13. Step 9 · Dispatch general-purpose (opus · serial · background)"]:::dispatch
  n13 --> n14{"14. Step 10 · Checker returned verdicts?"}
  n14 -->|"Yes"| n14a["14a. Apply returned verdicts once"]:::state
  n14a --> n14b{"14b. All checklist items 1 to 19 covered?"}
  n14 -->|"Error or empty"| n15["15. Say check incomplete"]
  n14b -->|"No"| n15
  n14b -->|"Yes"| n16["16. Step 11 · Run check-report.py again"]:::hook
  n15 --> n16
  n16 --> n17{"17. Report check result?"}
  n17 -->|"1 and lower tiers remain"| n17a["17a. Cut and name the lowest finding of the lowest tier"]:::state
  n17a --> n16
  n17 -->|"2"| n17b["17b. Fix report shape"]:::state
  n17b --> n16
  n17 -->|"3"| n17c["17c. Correct report path"]
  n17c --> n16
  n17 -->|"1 and only Bloqueia remains"| n17d["17d. Keep findings and relay word count"]
  n17 -->|"0"| n18["18. Step 12 · Report path, cuts, inapplicable items, check result, and word count"]
  n17d --> n18

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

## Pseudo-code

```python
# 1 · Engineer requests a contract review.
def review_contract(request):
    load_drive_and_slack_read_tools()  # 2 · Step 1
    while True:
        sources = read_contract_comments_thread_reference_and_baseline(request)  # 3 ·
        if every_source_is_whole_and_parsed(sources):  # 4 · Step 2
            break
        # Ask about retry, local export, or abort.
        response = explain_source_issue_and_ask_engineer()  # 4a ·
        if response.abort:
            return  # 4b ·
        if only_reference_failed(sources) and response.drops_reference:
            record_reference_dropped(sources)
            break
        request = use_authorized_retry_or_export(response)
    save_doc_and_thread_to_scratchpad(sources)  # 5 · Step 3
    if unknown_operation_goals(sources):  # 6 · Step 4
        batch_ask_goals_and_rank_unanswered_as_generic_consumers()  # 6a ·
    findings = review_checklist_and_tier_findings(sources)  # 7 · Step 5

    if sources.baseline:  # 8 · Step 6
        if source_line_differs(sources):  # 8a ·
            answer = ask_engineer_to_confirm_source()  # 8a1 ·
            if answer == "different doc":
                return  # 8a1a ·
        findings = recheck_and_mark_resolved_or_recurring(findings)  # 8b ·
    report = write_fresh_portuguese_report_from_template(findings)  # 9 · Step 7
    cuts = []
    while True:
        result = check_report(report)  # 10 · Step 8
        match result.exit_code:  # 11 ·
            case 0:
                break
            case 1 if report.has_lower_tier_findings():
                cuts.append(cut_lowest_finding_of_lowest_tier(report))  # 11a ·
            case 1:
                relay_word_count(result)  # 11d ·
                break
            case 2:
                fix_report_shape(report)  # 11b ·
            case 3:
                report = correct_report_path(report)  # 11c ·

    # 12 · Continue to the independent checklist check.
    verdicts = dispatch_checklist_review_once(sources, report, cuts)  # 13 · Step 9
    complete = False
    if verdicts:  # 14 · Step 10
        apply_returned_verdicts_once(report, verdicts)  # 14a ·
        complete = covers_items_1_to_19(verdicts)  # 14b ·
    if not complete:
        say_check_incomplete()  # 15 ·

    while True:
        result = check_report(report)  # 16 · Step 11
        match result.exit_code:  # 17 ·
            case 0:
                break
            case 1 if report.has_lower_tier_findings():
                cuts.append(cut_and_name_lowest_finding(report))  # 17a ·
            case 1:
                relay_word_count(result)  # 17d ·
                break
            case 2:
                fix_report_shape(report)  # 17b ·
            case 3:
                report = correct_report_path(report)  # 17c ·
    present_results(report, cuts, complete, result.word_count)  # 18 · Step 12
```
