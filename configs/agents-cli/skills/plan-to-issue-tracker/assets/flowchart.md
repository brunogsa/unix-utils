---
words-budget: off
lines-budget: off
---

# Export a plan to an issue tracker

Export an approved plan to Linear, Jira or GitHub issues and record their links in the plan. Follow the [owning skill](../SKILL.md) if the two disagree.

Every tracker call runs through the [issue-tracker](../../issue-tracker/SKILL.md) skill. Each diagram node needs a matching numbered comment in the pseudo-code.

## Glossary

- **`--auto`** runs unattended. Choosing this option approves the export. A missing tracker or container stops the run. The skill chooses the recommended label.

- A **Blocked-by link** points to a parent PR, a clarification issue or a verified external blocker. Validate dependencies before writing any issue.

- **Check access** runs before any tracker call. Use the issue-tracker operation for every tracker.

- A **`[Clarify]`** task sits outside the PR Breakdown. Its separate issue can block PRs.

- A **Container** holds issues in a Linear initiative or project, a Jira project or epic, or a GitHub repo or Projects v2 project.

- **Handback** gives the user the issue or container URL when the skill cannot safely change an existing record.

- An **In-flight issue** has status In Progress, In Review, Done, or an unknown status. Return it to the user unchanged.

- The **`Issues:` line** identifies the tracker and container with `Issues: <tracker> \`<container URL>\``. A legacy `Linear:` line means tracker `linear` until 2027-03-19.

- **PR** means pull request. Each PR heading in the plan's PR Breakdown maps to one issue.

- **PT-BR** means Brazilian Portuguese. Use it for exported issue text, comments, and the container description.

- The **Recorded issue URL** in `**Issue**:` or the legacy `**Linear**:` field identifies a previous export. Without a URL, the skill looks for a title match.

- **Taxonomy** covers the tracker's live teams, containers, labels, and milestones. Application and Issue Type each take one value where those label groups exist.

- **`unsupported`** means the tracker lacks a concept, such as teams on Jira and GitHub. Skip the step and report it.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  access["Resolve the tracker and check access"]:::start
  inputs["Parse the plan and resolve the container"]
  issues["Resolve labels, find existing issues, and write in plan order"]
  relations["Verify links and publish decisions and container context"]
  stopped(["Close without issue writes"])
  partial(["Report completed and missing issues"])

  access -->|"Reachable tracker and approved export"| inputs
  access -->|"No access, approval declined, or no tracker under --auto"| stopped
  inputs -->|"Validated dependencies, verified prerequisites and live taxonomy"| issues
  inputs -->|"Invalid plan, unverified prerequisites, zero PRs or missing container under --auto"| stopped
  issues -->|"Each eligible issue recorded"| issues
  issues -->|"Eligible entries exhausted"| relations
  issues -->|"Issue write failed"| partial

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Resolve the tracker and check access

The first phase uses only local reads and the access check. Without access or explicit approval, the skill makes zero tracker calls.

```mermaid
flowchart TD
  n1(["1. /plan-to-issue-tracker with optional plan path and --auto"]):::start
  n2["2. Step 1 · Read Issues: or legacy Linear: from the public copy"]
  n3{"3. Does the plan name a tracker?"}
  n3a{"3a. Running under --auto?"}
  n3a1(["3a1. Stop with an error naming tracker"])
  n3b["3b. Ask once for tracker, container and team, with a do-not-export option"]:::gate
  n3c{"3c. Did the user decline?"}
  n3c1(["3c1. Close without tracker calls"])
  n4["4. Check access: /issue-tracker Check access"]:::hook
  n5{"5. Does the tracker have access?"}
  n5a(["5a. Name the missing prerequisite and stop"])
  n6{"6. Did the plan name the tracker, without --auto?"}
  n6a{"6a. Ask once whether to export to that tracker"}:::gate
  n6a1(["6a1. Close without tracker calls"])
  n7(["7. Continue to parsing the plan"])

  n1 --> n2 --> n3
  n3 -->|"No"| n3a
  n3a -->|"Yes"| n3a1
  n3a -->|"No"| n3b --> n3c
  n3c -->|"Yes"| n3c1
  n3c -->|"No"| n4
  n3 -->|"Yes"| n4
  n4 --> n5
  n5 -->|"No"| n5a
  n5 -->|"Yes"| n6
  n6 -->|"Yes"| n6a
  n6a -->|"Declined"| n6a1
  n6a -->|"Approved"| n7
  n6 -->|"No"| n7

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Parse the plan and resolve the container

Validate both graphs and their projection on the public plan copy. For milestones, verify entry requirements against the local index. Each outside dependency needs a verified outcome or blocking issue.

```mermaid
flowchart TD
  n7(["7. Step 2 · Validate dependencies and parse the public PR breakdown"]):::start
  n7a{"7a. Did validation, parsing and milestone checks pass?"}
  n7b(["7b. Report the blocker and stop before any tracker write"])
  n8{"8. Does the breakdown contain any PRs?"}
  n8a(["8a. Report zero PRs and zero issue writes"])
  n9["9. Step 3 · Run /issue-tracker Read taxonomy before any write"]:::skill
  n10{"10. Is the container named by the Issues: line or the 3b answer?"}
  n10a{"10a. Running under --auto?"}
  n10a1(["10a1. Stop with an error naming container"])
  n10b["10b. Ask once for container and team, with the recommendation first"]:::gate
  n11{"11. Did the tracker fail before any write was possible?"}
  n11a(["11a. Name the failed call and continue with the plan alone"])
  n12(["12. Carry the parsed plan and selected taxonomy into issue preparation"])

  n7 --> n7a
  n7a -->|"No"| n7b
  n7a -->|"Yes"| n8
  n8 -->|"No"| n8a
  n8 -->|"Yes"| n9 --> n10
  n9 -->|"Read failed"| n11
  n10 -->|"No"| n10a
  n10a -->|"Yes"| n10a1
  n10a -->|"No"| n10b --> n11
  n10 -->|"Yes"| n11
  n11 -->|"Yes"| n11a
  n11 -->|"No"| n12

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
  n13(["13. Plan and live tracker taxonomy"]):::start
  n14["14. Step 4 · Derive one Application and Issue Type per entry, where those groups exist"]
  n15{"15. Do any entries have ambiguous labels?"}
  n15a["15a. Ask per ambiguous entry and defer its write, or take the recommended value under --auto"]:::gate
  n16["16. Step 5 · Read the issue write rules before the first write"]
  n17{"17. Any eligible entries left in plan order?"}
  n17a["17a. Match by recorded URL, then by /issue-tracker title search if absent"]:::skill
  n17b{"17b. Did title search find several matches?"}
  n17b1["17b1. Show each candidate and status and ask for one, or choose none under --auto"]:::gate
  n17c{"17c. Is the match in flight, of unknown status, or unchosen?"}
  n17c1["17c1. Hand it back with the issue URL and status"]
  n17d["17d. Create or update through /issue-tracker, only where content differs"]:::skill
  n17e{"17e. Did the issue write fail?"}
  n17e1(["17e1. Step 6 · Stop and name completed and missing issues, then offer a retry"])
  n17f["17f. Record the backticked URL in the Issue field, and the Issues: line once"]:::state
  n18(["18. Send existing issues to dependency and context updates"])

  n13 --> n14 --> n15
  n15 -->|"Yes"| n15a --> n16
  n15 -->|"No"| n16
  n16 --> n17
  n17 -->|"Yes"| n17a --> n17b
  n17 -->|"No"| n18
  n17b -->|"Yes"| n17b1 --> n17c
  n17b -->|"No"| n17c
  n17c -->|"Yes"| n17c1 --> n17f
  n17c -->|"No or no match"| n17d --> n17e
  n17e -->|"Yes"| n17e1
  n17e -->|"No"| n17f --> n17

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Verify links and publish decisions and container context

Wait until both issues exist before linking them. If a later operation fails, keep the changes that already succeeded.

```mermaid
flowchart TD
  n19(["19. Existing issues from the export"]):::start
  n20["20. Collect parent PR, clarification and external blockers for editable issues"]
  n21["21. Run /issue-tracker Link blocked-by, then Read blocked-by, for links with both endpoints"]:::skill
  n22{"22. Any link left unwritten?"}
  n22a["22a. Name both ends and continue with the remaining operations"]
  n23["23. Post one PT-BR /issue-tracker Comment per PR with recorded decisions"]:::skill
  n24{"24. Is there an adjacent spec?"}
  n24a["24a. Leave the container description as found"]
  n25{"25. Is the description unsupported, or written outside this export?"}
  n25a["25a. Hand it back with the container URL, or record the unsupported skip"]
  n26["26. Run /issue-tracker Update container description with the spec's Background and Functional Decisions in PT-BR"]:::skill
  n27["27. Record any rejected comment or container description update"]
  n28(["28. Step 7 · Report the URL tree, handbacks, skips, and every incomplete write"])

  n19 --> n20 --> n21 --> n22
  n22 -->|"Yes"| n22a --> n23
  n22 -->|"No"| n23
  n23 --> n24
  n24 -->|"No"| n24a --> n27
  n24 -->|"Yes"| n25
  n25 -->|"Yes"| n25a --> n27
  n25 -->|"No"| n26 --> n27
  n27 --> n28

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

The function names illustrate the steps. They do not refer to real APIs, so this code cannot run.

```python
def export_plan_to_tracker(path=None, auto=False):                    # 1 ·
    original = resolve_given_recent_or_requested_path(path)
    public_path = public_document_copy(original)
    spec = public_copy_if_present(find_adjacent_spec(original))
    tracker, container = read_issues_line_or_legacy_linear_line(public_path)  # 2 · Step 1
    asked_inputs = None
    if not tracker:                                                   # 3 ·
        if auto:                                                      # 3a ·
            return error_missing_input("tracker")                     # 3a1 ·
        # Container and team are free text: no taxonomy before the tracker.
        asked_inputs = ask_once_for_tracker_container_and_team()      # 3b ·
        if asked_inputs.declined:                                     # 3c ·
            return                                                    # 3c1 ·
        tracker = asked_inputs.tracker
    access = check_access(tracker)                                    # 4 · /issue-tracker Check access
    if not access.ok:                                                 # 5 ·
        return report_missing_prerequisite(access)                    # 5a ·
    if asked_inputs is None and not auto:                             # 6 ·
        if not ask_once_for_export_approval(tracker):                 # 6a ·
            return                                                    # 6a1 ·

    plan = validate_graphs_and_projection_then_parse(public_path)     # 7 · Step 2
    if plan.failed or not milestone_requirements_verified(plan):     # 7a ·
        return report_blocker_without_writes(plan)                    # 7b ·
    if not plan.prs:                                                  # 8 ·
        return report_no_prs()                                        # 8a ·
    try:
        # A kind returned as unsupported, such as Jira teams, is skipped.
        taxonomy = issue_tracker_read_taxonomy(tracker)               # 9 · Step 3
        destination = container or (asked_inputs and asked_inputs.container) # 10 ·
        if not destination:
            if auto:                                                  # 10a ·
                return error_missing_input("container")               # 10a1 ·
            destination = ask_once_for_container_and_team(taxonomy)   # 10b ·
        destination = resolve_named_answers_against(taxonomy, destination)
        taxonomy = read_container_milestones(tracker, taxonomy, destination)
    except TrackerUnavailable as failure:                             # 11 ·
        return report_plan_only_with_failed_call(plan, failure)       # 11a ·

    return export_resolved_plan(original, plan, spec, tracker, taxonomy, destination, auto) # 12 ·


def export_resolved_plan(original, plan, spec, tracker, taxonomy, destination, auto): # 13 ·
    # Flat Jira and GitHub labels hold no groups, so those entries get no label.
    entries = derive_single_select_labels(plan, taxonomy)             # 14 · Step 4
    for entry in ambiguous_label_entries(entries):                    # 15 ·
        ask_or_take_recommended_and_defer(entry, auto)                # 15a ·
    rules = read_issue_write_rules()                                  # 16 · Step 5

    outcome = start_export_record(tracker, destination)
    for entry in ready_entries_in_plan_order(entries):                # 17 ·
        # If a failed lookup makes a first write impossible, use the plan-only path.
        match = match_by_issue_or_legacy_linear_field_then_title(entry, destination) # 17a ·
        if match.is_ambiguous:                                        # 17b ·
            match = ask_user_to_choose_or_choose_none_under_auto(match, auto) # 17b1 ·
        if match.unchosen or (match.exists and is_in_flight_or_unknown(match.status)): # 17c ·
            outcome.record_handed_back_issue(entry, match)            # 17c1 ·
            issue = match
        else:
            # Set a milestone only for feature PRs. Leave Issue Origin to its owner.
            # Use the plan's content for issue titles and task bodies, in PT-BR.
            issue = issue_tracker_create_or_update_changed_fields(entry, match, rules) # 17d ·
            if issue.write_failed:                                    # 17e ·
                offer_retry_and_record_partial_export(outcome, entry) # 17e1 · Step 6
                return report_url_tree(plan, outcome)

        # Renames a legacy **Linear** field to **Issue** in the same write.
        record_issue_url_in_backticks(original, entry, issue)             # 17f ·
        if issue.created and outcome.is_first_creation:
            write_issues_line_replacing_legacy_linear_line(original, tracker, destination)
        outcome.record_issue(entry, issue)

    return export_context_and_report(plan, spec, outcome)                   # 18 ·


def export_context_and_report(plan, spec, outcome):                         # 19 ·
    blockers = collect_blockers_for_editable_issues(plan, outcome)    # 20 ·
    link_results = link_blocked_by_and_read_back(blockers, outcome)   # 21 ·
    if link_results.unwritten:                                        # 22 ·
        record_missing_link_endpoints(outcome, link_results)          # 22a ·

    comments = comment_pt_br_decisions_for_prs_with_decisions(plan, outcome) # 23 ·
    has_spec = spec is not None                                      # 24 ·
    description = None
    if not has_spec:
        leave_container_description_as_found()                        # 24a ·
    elif description_unsupported_or_externally_authored(outcome):     # 25 ·
        record_description_handback_or_skip(outcome)                  # 25a ·
    else:
        description = update_container_description_from_spec(spec, outcome) # 26 ·

    record_rejected_context_writes(outcome, comments, description)    # 27 ·
    return report_url_tree_skips_and_incomplete_writes(plan, outcome) # 28 · Step 7
```
