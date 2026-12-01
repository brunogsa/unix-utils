---
words-budget: 2048
---

# Export a plan to Linear

Project an approved plan into Linear issues and record their links in the plan. The [owning skill](../SKILL.md) defines the procedure.

Numbered comments link the pseudo-code steps to their diagram nodes.

## Glossary

- **`blockedBy`** - A dependency pointing to an existing PR or Clarify issue. All three plan dependency checks must accept the graph before it is copied.

- **`[Clarify]`** - A task outside the PR Breakdown that gets a separate issue and can block PRs.

- **Handback** gives the user the issue or project URL when the skill cannot safely change an existing record.

- **In-flight issue** - In Progress, In Review, Done, or an unknown status. Hand it back to the user without changing it.

- **`linear=true` / `linear=false`** - Local module availability. Only an enabled module can prompt for export.

- **PR** - Pull request. Each PR heading in the plan’s PR Breakdown maps to one issue.

- **PT-BR** - Brazilian Portuguese. Use it for exported issue text, comments, and the project description.

- **Recorded issue URL** identifies a previous export. When a PR or Clarify task has no recorded URL, the skill looks for a title match.

- **SDD** - Spec-driven development. The plan remains the source of truth for tasks, decisions, dependencies, and tests.

- **Taxonomy** - Live Linear teams, initiatives, projects, labels, and project milestones. Application and Issue Type each take one value.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  inputs["Check availability and resolve export inputs"]:::start
  issues["Resolve labels, find existing issues, and write in plan order"]
  relations["Verify relations and publish decisions and project context"]
  stopped(["Close without issue writes"])
  partial(["Report completed and missing issues"])

  inputs -->|"Approved export with a parsed plan and live taxonomy"| issues
  inputs -->|"Module unavailable, approval declined, or zero PRs"| stopped
  issues -->|"Each eligible issue recorded"| issues
  issues -->|"Eligible entries exhausted"| relations
  issues -->|"Issue write failed"| partial

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Check availability and resolve export inputs

The first phase uses only local reads and read-only Linear calls. Without the module or explicit approval, the skill makes zero Linear calls.

```mermaid
flowchart TD
  n1(["1. /sdd-to-linear with optional plan path"]):::start
  n2["2. Step 1 · Read linear= from get-enabled-modules.py"]:::hook
  n3{"3. Is the Linear module enabled?"}
  n3a(["3a. Report that the optional module is absent"])
  n4{"4. Ask once whether to export to Linear"}:::gate
  n4a(["4a. Close without Linear calls"])
  n5["5. Step 2 · Resolve and parse the plan’s PR Breakdown"]
  n6{"6. Does the breakdown contain any PRs?"}
  n6a(["6a. Report zero PRs and zero issue writes"])
  n7["7. Step 3 · Read the live taxonomy before any write"]
  n8{"8. Does the plan name the initiative, project, and team?"}
  n8a["8a. Ask once for all three, with the recommendation first"]:::gate
  n9{"9. Did the module fail before any write was possible?"}
  n9a(["9a. Name the failed call and continue with the plan alone"])
  n10(["10. Carry the parsed plan and selected taxonomy into issue preparation"])

  n1 --> n2 --> n3
  n3 -->|"No"| n3a
  n3 -->|"Yes"| n4
  n4 -->|"Declined"| n4a
  n4 -->|"Approved"| n5 --> n6
  n6 -->|"No"| n6a
  n6 -->|"Yes"| n7 --> n8
  n7 -->|"Read failed"| n9
  n8 -->|"No"| n8a --> n9
  n8 -->|"Yes"| n9
  n9 -->|"Yes"| n9a
  n9 -->|"No"| n10

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Resolve labels, find existing issues, and write in plan order

Each PR gets one issue. A Clarify task gets its own issue so a PR can depend on it. Keep working on unambiguous entries while answers are pending.

```mermaid
flowchart TD
  n11(["11. Plan and live Linear taxonomy"]):::start
  n12["12. Step 4 · Derive one Application and Issue Type per PR or Clarify task"]
  n13{"13. Do any entries have ambiguous labels?"}
  n13a["13a. Ask per ambiguous entry and defer its write until answered"]:::gate
  n14["14. Step 5 · Read the issue write rules before the first write"]
  n15{"15. Any eligible entries left in plan order?"}
  n15a["15a. Match by recorded URL, then title if absent"]
  n15b{"15b. Did title search find several matches?"}
  n15b1["15b1. Show each candidate and status, then ask the user to select one"]:::gate
  n15c{"15c. Is the matched issue already in flight or status unknown?"}
  n15c1["15c1. Hand it back with the issue URL and status"]
  n15d["15d. Create missing issue, or update an eligible issue only if its content differs"]
  n15e{"15e. Did the issue write fail?"}
  n15e1(["15e1. Step 6 · Stop and name completed and missing issues, then offer a retry"])
  n15f["15f. Record the backticked issue URL and add the document Linear line after first creation"]:::state
  n16(["16. Send existing issues to dependency and context updates"])

  n11 --> n12 --> n13
  n13 -->|"Yes"| n13a --> n14
  n13 -->|"No"| n14
  n14 --> n15
  n15 -->|"Yes"| n15a --> n15b
  n15 -->|"No"| n16
  n15b -->|"Yes"| n15b1 --> n15c
  n15b -->|"No"| n15c
  n15c -->|"Yes"| n15c1 --> n15f
  n15c -->|"No or no match"| n15d --> n15e
  n15e -->|"Yes"| n15e1
  n15e -->|"No"| n15f --> n15

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Verify relations and publish decisions and project context

Write relations only after both issue endpoints exist. Backlog and Todo issues can receive plan updates. Preserve writes that already succeeded if a later operation fails.

```mermaid
flowchart TD
  n17(["17. Existing issues from the export"]):::start
  n18{"18. Did all three dependency graph checks accept the plan?"}
  n18a["18a. Record unexported dependencies for the report"]
  n19["19. Write and read back blockedBy relations with both endpoints available"]
  n20{"20. Any relation left unwritten?"}
  n20a["20a. Name both ends and continue with the remaining operations"]
  n21["21. Post one PT-BR decision comment per PR with recorded decisions"]
  n22{"22. Is there an adjacent spec?"}
  n22a["22a. Leave the project description as found"]
  n23{"23. Does the project have a description written outside this export?"}
  n23a["23a. Hand it back with the project URL"]
  n24["24. Write the spec’s Background and Functional Decisions in PT-BR"]
  n25["25. Record any rejected comment or project description update"]
  n26(["26. Step 7 · Report the URL tree, handbacks, and every incomplete write"])

  n17 --> n18
  n18 -->|"No"| n18a --> n21
  n18 -->|"Yes"| n19 --> n20
  n20 -->|"Yes"| n20a --> n21
  n20 -->|"No"| n21
  n21 --> n22
  n22 -->|"No"| n22a --> n25
  n22 -->|"Yes"| n23
  n23 -->|"Yes"| n23a --> n25
  n23 -->|"No"| n24 --> n25
  n25 --> n26

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

Function names represent workflow actions. They are illustrative and cannot run.

```python
def export_plan_to_linear(path=None):                                 # 1 ·
    enabled = read_linear_module_flag()                              # 2 · Step 1
    if not enabled:                                                  # 3 ·
        return report_module_absent()                                # 3a ·
    if not ask_once_for_export_approval():                            # 4 ·
        return                                                      # 4a ·

    plan = read_pr_breakdown(resolve_given_recent_or_requested_path(path)) # 5 · Step 2
    if not plan.prs:                                                 # 6 ·
        return report_no_prs()                                       # 6a ·
    try:
        taxonomy = read_live_taxonomy()                              # 7 · Step 3
        destination = plan.linear_destination                        # 8 ·
        if not destination:
            destination = ask_once_for_initiative_project_and_team(taxonomy) # 8a ·
        taxonomy = read_project_milestones(taxonomy, destination)
    except LinearModuleUnavailable as failure:                       # 9 ·
        return report_plan_only_with_failed_call(plan, failure)       # 9a ·

    return export_resolved_plan(plan, taxonomy, destination)         # 10 ·


def export_resolved_plan(plan, taxonomy, destination):                # 11 ·
    entries = derive_single_select_labels(plan, taxonomy)             # 12 · Step 4
    for entry in ambiguous_label_entries(entries):                    # 13 ·
        ask_per_entry_and_defer_until_answered(entry)                  # 13a ·
    rules = read_issue_write_rules()                                 # 14 · Step 5

    outcome = start_export_record(destination)
    for entry in ready_entries_in_plan_order(entries):                # 15 ·
        # If a failed lookup makes a first write impossible, use the plan-only path.
        match = match_issue_by_recorded_url_or_title(entry, destination) # 15a ·
        if match.is_ambiguous:                                        # 15b ·
            match = ask_user_to_choose_issue_with_statuses(match)     # 15b1 ·
        if match.exists and is_in_flight_or_unknown(match.status):    # 15c ·
            outcome.record_handed_back_issue(entry, match)            # 15c1 ·
            issue = match
        else:
            # Set a milestone only for feature PRs. Leave Issue Origin to its owner.
            # Use the plan's content for issue titles and task bodies.
            issue = create_or_update_only_changed_content(entry, match, rules) # 15d ·
            if issue.write_failed:                                   # 15e ·
                offer_retry_and_record_partial_export(outcome, entry) # 15e1 · Step 6
                return report_url_tree(plan, outcome)

        record_issue_url_in_backticks(plan, entry, issue)             # 15f ·
        if issue.created and outcome.is_first_creation:
            record_backticked_document_destination(plan, destination)
        outcome.record_issue(entry, issue)

    return export_context_and_report(plan, outcome)                   # 16 ·


def export_context_and_report(plan, outcome):                         # 17 ·
    if dependency_graph_checks_all_accepted(plan):                    # 18 ·
        relation_results = write_and_read_back_available_relations(plan, outcome) # 19 ·
        if relation_results.unwritten:                              # 20 ·
            record_missing_relation_endpoints(outcome, relation_results) # 20a ·
    else:
        record_dependencies_not_exported(outcome, plan)              # 18a ·

    comments = post_pt_br_decisions_for_prs_with_decisions(plan, outcome) # 21 ·
    spec = find_adjacent_spec(plan)                                   # 22 ·
    description = None
    if not spec:
        leave_project_description_as_found()                        # 22a ·
    elif project_description_is_externally_authored(outcome):         # 23 ·
        record_description_handoff_with_url(outcome)                # 23a ·
    else:
        description = write_pt_br_description_from_spec(spec, outcome) # 24 ·

    record_rejected_context_writes(outcome, comments, description)     # 25 ·
    return report_url_tree_and_incomplete_writes(plan, outcome)        # 26 · Step 7
```
