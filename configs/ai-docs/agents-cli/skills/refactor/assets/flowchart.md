# Refactor review flow

Scan changed code for simplifications and give the user a report they can act on. The [owning skill](../SKILL.md) defines the workflow. Numbered comments in the pseudo-code match the label IDs in the flowchart.

## Glossary

- **`--base-ref`** selects an explicit comparison base. The preparation script otherwise tries the upstream and then the shared resolver.

- **Path or glob** limits the scan. Omitting it scans the full set of unpushed and uncommitted files.

- **`--metrics`** adds size, nesting, complexity, and duplication measurements for committed changes. Exit 1 can still produce usable JSON.

- **Verdict** is the full findings file in the current working directory (CWD). `/address-verdicts` can apply selected findings later.

- **Scout** is a task documenting the other side of a split convention, with the number and paths of affected files.

- **Upstream** is the remote branch tracked by the current branch. The shared resolver tries other comparison bases if no upstream is available.

- **Reviewer** is the background agent that writes the verdict. Its write guard limits it to review artifacts and scratch files.

## Flowchart

### Overall flow

~~~mermaid
flowchart TD
  scope["Prepare the review scope"]:::start
  review["Dispatch the reviewer and present the verdict"]
  stopped(["Report the preparation failure"])

  scope -->|"Context and verdict path ready"| review
  scope -->|"Preparation failed"| stopped
  review -->|"Verdict absent or empty, re-dispatch"| review

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

### Prepare the review scope

An empty scope, missing repository, or unresolved base stops the run. The preparation script supplies the reason.

~~~mermaid
flowchart TD
  n1(["1. Invoke /refactor or start the refactor review leg"]):::start
  n2{"2. Path or glob supplied?"}
  n2a["2a. Include the path or glob in preparation arguments"]
  n2b["2b. Prepare all changed files"]
  n3["3. Step 1 · Create scratch directory and run prep-refactor-context.sh"]:::hook
  n4{"4. Preparation succeeded?"}
  n4a["4a. Report the preparation failure and stop"]
  n5{"5. Metrics requested?"}
  n5a["5a. Step 1 · Measure committed changes once and record JSON or failure"]:::hook
  n6["6. Step 2 · Reserve timestamped verdict path in CWD"]:::state
  n7["7. Continue to reviewer dispatch"]

  n1 --> n2
  n2 -->|"Yes"| n2a --> n3
  n2 -->|"No"| n2b --> n3
  n3 --> n4
  n4 -->|"No"| n4a
  n4 -->|"Yes"| n5
  n5 -->|"Yes"| n5a --> n6
  n5 -->|"No"| n6
  n6 --> n7

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Dispatch the reviewer and present the verdict

The reviewer reads the prepared files, writes the verdict, and checks its finding bodies. Re-dispatch if the verdict is absent or empty.

~~~mermaid
flowchart TD
  n8(["8. Start review with the prepared context and verdict path"]):::start
  n9[["9. Step 2 · Dispatch reviewer (agent-pinned · serial · background)"]]:::dispatch
  n9a["9a. Guard reviewer writes with check-reviewer-writes.sh"]:::hook
  n9b["9b. Check finding bodies and retry flagged prose up to twice"]:::hook
  n10{"10. Verdict exists and is nonempty?"}
  n10a["10a. Treat the run as failed and re-dispatch"]
  n11["11. Step 3 · Read the complete verdict"]
  n12["12. Step 3 · Print the compact findings index and remaining body violations"]
  n13["13. Step 3 · Give the verdict path and invite the user to open it"]
  n14["14. Step 3 · Add one tasklist Scout per split convention with counts and paths"]:::state
  n15["15. End the report-only review"]

  n8 --> n9
  n9 -.->|"Write guard"| n9a
  n9 --> n9b --> n10
  n10 -->|"No"| n10a --> n9
  n10 -->|"Yes"| n11 --> n12 --> n13 --> n14 --> n15

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

## Pseudo-code

Function names represent orchestrator actions. Numbered comments refer to diagram nodes.

~~~python
def refactor(args):                                                  # 1 ·
    path_args = []
    if args.path_or_glob:                                             # 2 ·
        path_args = [args.path_or_glob]                               # 2a ·
    else:
        path_args = all_changed_paths_argument()                     # 2b ·
    work_dir, result = prepare_refactor_context(                     # 3 · Step 1
        args.base_ref, path_args
    )
    if not result.ok:                                                # 4 ·
        return report_preparation_failure(result)                    # 4a ·
    if args.metrics:                                                 # 5 ·
        measure_committed_changes_once(work_dir, args.base_ref)      # 5a · Step 1
    verdict_path = reserve_timestamped_verdict_in_cwd()              # 6 · Step 2
    return review_and_present(work_dir, verdict_path)                # 7 ·


def review_and_present(work_dir, verdict_path):                       # 8 ·
    while True:
        reviewer = dispatch_code_reviewer(work_dir, verdict_path)   # 9 · Step 2
        # 9a · The write hook permits only the verdict output.
        check_finding_bodies_with_two_rewrites(reviewer)              # 9b ·
        if present_and_non_empty(verdict_path):                       # 10 ·
            break
        report_failed_reviewer_and_retry()                            # 10a ·
    findings = read_verdict(verdict_path)                            # 11 · Step 3
    print_compact_index_and_body_violations(findings)                 # 12 · Step 3
    invite_user_to_open(verdict_path)                                 # 13 · Step 3
    for scout in reviewer.split_conventions:                          # 14 · Step 3
        add_scout_task(scout.count, scout.paths)
    return                                                            # 15 ·
~~~
