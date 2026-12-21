---
words-budget: off
lines-budget: off
---

# SDD Test Review flow

Check whether the tests named by a spec-driven development plan exist. The [owning skill](../SKILL.md) defines the workflow. Numbered pseudo-code comments match diagram node IDs.

## Glossary

- **`--base-ref`** selects the Git comparison point for detecting added tests.

- For a **prepared review**, the coordinator supplies the commit, selected plan and task IDs, verdict path, and result of checking the branch for unplanned tests.

- **Task IDs** limit the planned-test check to selected tasks. The unplanned-test check uses titles from the whole plan.

- **Unplanned test** is a test the branch added whose behavior matches no planned title.

- **Verdict** records which planned titles were found, which are missing, and which added tests were unplanned.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  n1(["1. Start /compare-plan-and-tests"]):::start
  n2{"2. Caller supplied prepared inputs?"}
  n2a["2a. Receive reviewed commit, selected tasks, and output path"]
  n3["3. Steps 1 to 3 · Resolve standalone scope and reserve verdict path"]
  n4["4. Step 4 · Dispatch test-reviewer (agent-pinned · serial · background)"]:::dispatch
  n5["5. Steps 5 and 6 · Check planned titles and compare added tests"]
  n6{"6. Prepared run?"}
  n6a(["6a. Return verdict to coordinator"])
  n7{"7. Step 7 · Verdict present and nonempty?"}
  n7a(["7a. Report failed review"])
  n8(["8. Read verdict and report plan, checked tasks, counts, and findings"])

  n1 --> n2
  n2 -->|"Yes"| n2a --> n5
  n2 -->|"No"| n3 --> n4 --> n5
  n5 --> n6
  n6 -->|"Yes"| n6a
  n6 -->|"No"| n7
  n7 -->|"First missing or empty result"| n4
  n7 -->|"Unavailable after retry"| n7a
  n7 -->|"Yes"| n8

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
```

### Resolve standalone scope

```mermaid
flowchart TD
  n9["9. Step 1 · Use the readable plan argument or look for plans in CWD"]
  n10{"10. How many matching plans?"}
  n10a(["10a. Report no plan and stop"])
  n10b["10b. Ask which plan to use"]:::gate
  n11["11. Step 2 · Resolve task IDs and record their status markers"]
  n12{"12. Each ID matches exactly one task heading?"}
  n12a(["12a. Report missing or duplicate ID and stop"])
  n13["13. Resolve supplied or default base ref"]
  n14{"14. Base equals HEAD?"}
  n14a(["14a. Ask for a different --base-ref"]):::gate
  n15["15. Step 3 · Reserve standalone verdict path"]:::state

  n9 --> n10
  n10 -->|"None"| n10a
  n10 -->|"Several"| n10b --> n11
  n10 -->|"One"| n11
  n11 --> n12
  n12 -->|"No"| n12a
  n12 -->|"Yes"| n13 --> n14
  n14 -->|"Yes"| n14a
  n14 -->|"No"| n15

  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

### Check planned titles and compare added tests

```mermaid
flowchart TD
  n16{"16. Step 5 · Selected task remaining?"}
  n16a{"16a. Explicit skip decision?"}
  n16a1["16a1. Report the opt-out reason"]
  n16b["16b. Extract task's planned test titles"]:::hook
  n16c{"16c. Extraction result?"}
  n16c1["16c1. Mark parse failure as inconclusive"]
  n16c2["16c2. Report no planned titles"]
  n16d["16d. Search exact titles then semantic matches and record evidence"]
  n17{"17. Prepared run?"}
  n17a["17a. Read caller's unplanned-test result"]
  n18["18. Compute added tests against the whole plan once"]:::hook
  n19{"19. Comparison usable?"}
  n19a["19a. Report the failure as inconclusive"]
  n20["20. Describe unmatched tests and record learning for each"]:::state
  n21["21. Step 6 · Write verdict, including zero findings"]:::state

  n16 -->|"Yes"| n16a
  n16a -->|"Yes"| n16a1 --> n16
  n16a -->|"No"| n16b --> n16c
  n16c -->|"Failure"| n16c1 --> n16
  n16c -->|"Empty success"| n16c2 --> n16
  n16c -->|"Titles"| n16d --> n16
  n16 -->|"No"| n17
  n17 -->|"Yes"| n17a --> n19
  n17 -->|"No"| n18 --> n19
  n19 -->|"No"| n19a --> n21
  n19 -->|"Yes"| n20 --> n21

  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

## Pseudo-code

Function names describe what the coordinator does. Numbered comments refer to diagram nodes.

```python
def sdd_test_review(args, caller):  # 1 ·
    if caller.has_prepared_inputs:  # 2 ·
        inputs = caller.review_inputs()  # 2a ·
        verdict = check_tests_and_write_verdict(inputs)  # 5 · Steps 5 and 6
        # 6 · Prepared review returns to its coordinator.
        return verdict  # 6a ·

    inputs = resolve_standalone_scope(args)  # 3 · Steps 1 to 3
    if inputs.stopped:
        return
    for attempt in range(2):
        if attempt:
            inputs.path = fresh_verdict_path()
        dispatch_test_reviewer(inputs)  # 4 · Step 4, runs 5
        if verdict_present_and_nonempty(inputs.path):  # 7 · Step 7
            return report_full_verdict(read_end_to_end(inputs.path))  # 8 ·
    return report_failed_review()  # 7a ·


def resolve_standalone_scope(args):
    plans = find_plans(args.plan_file)  # 9 · Step 1
    match len(plans):  # 10 ·
        case 0:
            return stop("No plan")  # 10a ·
        case 1:
            plan = plans[0]
        case _:
            plan = ask_which_plan_to_use(plans)  # 10b ·
    tasks = resolve_tasks_and_statuses(plan, args.task_ids)  # 11 · Step 2
    if not each_id_matches_once(tasks):  # 12 ·
        return stop("Missing or duplicate task ID")  # 12a ·
    base = args.base_ref or resolve_default_base_ref()  # 13 ·
    if base == head():  # 14 ·
        return ask_for_base_ref()  # 14a ·
    return reserve_verdict_path(plan, tasks, base, args.out_dir)  # 15 · Step 3


def check_tests_and_write_verdict(inputs):
    for task in inputs.tasks:  # 16 · Step 5
        if task.explicit_skip_decision:  # 16a ·
            report_opt_out(task, task.stated_reason)  # 16a1 ·
            continue
        result = extract_planned_tests(inputs.plan, task)  # 16b ·
        match result:  # 16c ·
            case Failure():
                mark_parse_failure_inconclusive(task)  # 16c1 ·
            case []:
                report_no_planned_titles(task)  # 16c2 ·
            case titles:
                check_exact_then_semantic_matches(titles, inputs.source_tree)  # 16d ·

    if inputs.prepared:  # 17 ·
        added = inputs.unplanned_test_result  # 17a ·
    else:
        added = compare_branch_additions_with_whole_plan(inputs)  # 18 ·
    if not added.usable:  # 19 ·
        mark_comparison_failure_inconclusive(added)  # 19a ·
    else:
        describe_and_record_unplanned_tests(added)  # 20 ·
    return write_verdict(inputs.path)  # 21 · Step 6
```
