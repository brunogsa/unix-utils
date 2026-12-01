# Test-SDD flowchart

The [skill instructions](../SKILL.md) define the workflow. Numbered pseudo-code comments match diagram nodes.

## Glossary

- **`--base-ref`** selects the Git comparison point for detecting added tests. **HEAD** is the checked-out commit.

- **CWD** is the current working directory and default search and output location.

- **Learning store** tracks each unplanned test to improve future plans.

- **N/A** means not applicable for tasks without planned titles.

- **`--out-dir`** overrides the verdict directory. Quality gate uses its run directory.

- **SDD** means spec-driven development. The plan supplies the expected test titles.

- **Task IDs** are numeric. Pass a comma-separated list or check every task by default.

- **Task status markers** such as `[Done]`, `[Blocked]`, `[Deferred]`, and `[Dropped]` appear in the verdict. An explicit skip opts out.

- **Verdict** is the findings file. **Recommended** marks a missing planned test. One **Nit** lists all tests added outside the plan.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  scope["Resolve the plan, tasks, and base"]:::start
  presence["Check each selected task"]
  additions["Compare branch additions and present the verdict"]
  stopped(["Report the scope error"])

  scope -->|"Scope and verdict path ready"| presence
  scope -->|"No plan, invalid task ID, or base equals HEAD"| stopped
  presence -->|"Record a result per selected task"| presence
  presence -->|"Selected tasks exhausted"| additions
  additions -->|"Verdict missing on first attempt, re-dispatch once"| presence

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Resolve the plan, tasks, and base

`resolve-base-ref.sh` selects the default base. Quality gate can supply its comparison range.

```mermaid
flowchart TD

  n1(["1. Request the planned-test presence check"]):::start --> n2["2. Step 1 · Use the readable plan argument or look for plan files in CWD"]
  n2 --> n3{"3. How many matching plans?"}
  n3 -->|"None"| n3a(["3a. Stop and report no plan"])
  n3 -->|"Several"| n3b["3b. Ask the user to choose from the numbered plans"]:::gate
  n3b --> n4["4. Step 2 · Resolve task IDs and record their status markers"]
  n3 -->|"One"| n4
  n4 --> n5{"5. Each ID matches exactly one task heading?"}
  n5 -->|"No"| n5a(["5a. Stop and report the missing or duplicate ID"])
  n5 -->|"Yes"| n6["6. Resolve the supplied or default base ref"]
  n6 --> n7{"7. Base equals HEAD?"}
  n7 -->|"Yes"| n7a(["7a. Stop and ask for a different --base-ref"]):::gate
  n7 -->|"No"| n8["8. Step 3 · Mint a branch-slugged, timestamped verdict path"]:::state

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

### Check each selected task

```mermaid
flowchart TD

  n9["9. Step 4 · Dispatch test-reviewer (agent-pinned · serial · background)"]:::dispatch
  n9 -.->|"Guarded by"| n9a["9a. Hook: check-reviewer-writes"]:::hook
  n9 --> n10{"10. Step 5 · Selected task remaining?"}
  n10 -->|"Yes"| n10a{"10a. Task carries an explicit skip decision?"}
  n10a -->|"Yes"| n10a1["10a1. Report the opt-out with its stated reason"]
  n10a1 --> n10
  n10a -->|"No"| n10b["10b. Run extract-planned-tests-for-task.sh"]:::hook
  n10b --> n10c{"10c. Extraction result?"}
  n10c -->|"Exit 1 or 2"| n10c1["10c1. Record parse failure and mark the run inconclusive"]
  n10c1 --> n10
  n10c -->|"Empty success"| n10c2["10c2. Report N/A"]
  n10c2 --> n10
  n10c -->|"Titles"| n10d{"10d. Planned title remaining?"}
  n10d -->|"No"| n10
  n10d -->|"Yes"| n10d1["10d1. Search the working tree, including untracked files, for the exact title"]:::hook
  n10d1 --> n10d2{"10d2. Exact title found?"}
  n10d2 -->|"No"| n10d2a["10d2a. Check semantic matches and require a path and line"]
  n10d2a --> n10d3["10d3. Record citation or missing title"]
  n10d2 -->|"Yes"| n10d3
  n10d3 --> n10d
  n10 -->|"No"| n11["11. Continue to the whole-plan comparison"]

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

### Compare branch additions and present the verdict

Include the summary, opt-outs, and N/A tasks in the verdict.

```mermaid
flowchart TD

  n12["12. Step 5 · Run get-unplanned-tests.py against the base and whole plan"]:::hook
  n12 --> n13{"13. Unplanned-test script failed?"}
  n13 -->|"Yes"| n13a["13a. Record failure and mark the run inconclusive"]
  n13 -->|"No"| n14["14. Drop reworded planned titles and describe each remaining test"]
  n14 --> n15{"15. Any unplanned tests to record?"}
  n15 -->|"Yes"| n15a["15a. Append one learning record per unplanned test and report append failures"]:::state
  n15a --> n16["16. Step 6 · Write the full verdict, even with zero findings"]:::state
  n15 -->|"No"| n16
  n13a --> n16
  n16 --> n17{"17. Step 7 · Verdict present and non-empty?"}
  n17 -->|"Yes"| n18["18. Read the full verdict and report plan, checked tasks, counts, and findings"]
  n17 -->|"No, first attempt"| n17a["17a. Re-dispatch test-reviewer (agent-pinned · serial · background) once"]:::dispatch
  n17a --> n17
  n17 -->|"No, retry exhausted"| n17b(["17b. Report failure"])
  n18 --> n19(["19. Stop at the report"])

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

## Pseudo-code

```python
# 1 · Planned-test presence request.
def test_sdd(args):
    plans = find_plans(args.plan_file)  # 2 · Step 1
    match len(plans):  # 3 ·
        case 0:
            return stop("No plan")  # 3a ·
        case 1:
            plan = plans[0]
        case _:
            plan = ask_user_to_pick(plans)  # 3b ·
    tasks = resolve_tasks_and_statuses(plan, args.task_ids)  # 4 · Step 2
    if not each_id_matches_once(tasks):  # 5 ·
        return stop("Missing or duplicate task ID")  # 5a ·
    base = args.base_ref or resolve_default_base_ref()  # 6 ·
    if base == head():  # 7 ·
        return ask_for_base_ref()  # 7a ·
    path = mint_branch_timestamped_path(args.out_dir)  # 8 · Step 3

    dispatch_test_reviewer(plan, tasks, base, path)  # 9 · Step 4
    # 9a · check-reviewer-writes guards the dispatch.
    if not nonempty(path):  # 17 · Step 7
        dispatch_test_reviewer(plan, tasks, base, path)  # 17a ·
        if not nonempty(path):
            return report_failed_run()  # 17b ·
    report_full_verdict(read_end_to_end(path))  # 18 ·
    return  # 19 ·

def reviewer(plan, tasks, base, path):
    for task in tasks:  # 10 · Step 5
        if task.explicit_skip_decision:  # 10a ·
            report_opt_out(task, task.stated_reason)  # 10a1 ·
            continue
        rc, titles = extract_planned_tests(plan, task.id)  # 10b ·
        match rc, titles:  # 10c ·
            case (1 | 2, _):
                record_parse_failure_and_mark_inconclusive(task)  # 10c1 ·
                continue
            case (0, []):
                report_not_applicable(task)  # 10c2 ·
                continue
        for title in titles:  # 10d ·
            hit = search_working_tree_and_untracked(title)  # 10d1 ·
            if not hit:  # 10d2 ·
                hit = semantic_search_requiring_path_and_line(title)  # 10d2a ·
            record_title_citation_or_miss(title, hit)  # 10d3 ·

    # 11 · Continue to the whole-plan comparison.
    rc, added = get_unplanned_tests(plan, base)  # 12 · Step 5
    if rc == 2:  # 13 ·
        record_failure_and_mark_inconclusive()  # 13a ·
    else:
        unplanned = describe_tests_not_matching_planned_titles(added)  # 14 ·
        if unplanned:  # 15 ·
            append_learning_records_and_report_failures(unplanned)  # 15a ·
    write_full_verdict(path)  # 16 · Step 6
```
