# Auto Review flow

The [owning skill](../SKILL.md) defines the workflow. Update both views when it changes.

The numbered pseudo-code comments match the diagram node IDs.

## Glossary

- **Agent-pinned, background, and serial**. The reviewer uses the model set in its agent definition and runs as one background job.

- **Base ref** - The Git reference used as the comparison point. Pass a branch, commit, or relative reference such as `HEAD~2`.

- **`--check-run-dir`** - An existing quality-gate receipt directory for the reviewed commit. Without receipts, checker evidence is unavailable.

- **Design metrics**. Measurements of the changed code, such as size or complexity, prepared for the reviewer.

- **Focus** - An optional review direction supplied by the caller and passed unchanged to the reviewer.

- **`--metrics`** - Measures design metrics on the standalone run's prepared diff before dispatch. Quality gate runs metrics in its own leg.

- **Quality-gate leg**. One check in the larger quality-gate run. It inherits that run's context file selections.

- **[Scout]** - A tasklist entry for a file the reviewer flagged against documentation standards. The caller files it and the user decides whether to act.

- **Spec and plan** - Review inputs for expected behavior and implementation coverage. Standalone runs select each kind independently from the current working directory.

- **Verdict** - The timestamped Markdown findings file produced by the review pipeline.

## Flowchart

### From review inputs to a local verdict

```mermaid
flowchart TD
  resolve["Resolve the review base and select context files"]:::start
  dispatch["Dispatch the reviewer and report the verdict"]
  cancelled(["Cancel the review"])

  resolve -->|"Base and context selections resolved"| dispatch
  resolve -->|"Developer cancels context selection"| cancelled

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Resolve the review base and select context files

Base detection tries `origin/HEAD`, local `main`, then local `master`. A quality-gate leg uses that gate's document selections.

```mermaid
flowchart TD
  n1(["1. Invoke /auto-review for a local branch or commit range"]):::start
  n1 --> n2{"2. Is a base ref supplied?"}
  n2 -->|"Yes, use as supplied"| n3{"3. Is this a quality-gate leg?"}
  n2 -->|"No"| n2a["2a. Run resolve-base-ref.sh"]:::hook
  n2a --> n2b{"2b. Did the script resolve a base?"}
  n2b -->|"Yes"| n3
  n2b -->|"No"| n2b1["2b1. Ask the user which branch to diff against"]:::gate
  n2b1 --> n3
  n3 -->|"Yes"| n3a["3a. Use quality gate's document selections"]
  n3 -->|"No"| n4["4. Find top-level spec_*.md and plan_*.md candidates"]
  n4 --> n5{"5. Is there another document kind to resolve?"}
  n5 -->|"Yes"| n5a{"5a. How many candidates are there for that kind?"}
  n5a -->|"One"| n5a1["5a1. Use the file and print its path"]
  n5a -->|"None"| n5a2["5a2. Report that context kind is absent"]
  n5a -->|"Several"| n5a3["5a3. Ask for all, selected numbers, none, or cancel"]:::gate
  n5a3 -->|"Cancel"| n5a3a(["5a3a. Abort the review"])
  n5a3 -->|"Selection"| n5a3b["5a3b. Resolve the chosen files"]
  n5a1 --> n5
  n5a2 --> n5
  n5a3b --> n5
  n5 -->|"Neither kind remains"| n6["6. Set context to absolute paths or &lt;none&gt;"]
  n3a --> n6

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

### Dispatch the reviewer and report the verdict

The reviewer runs the [code review pipeline](../../code-review-pipeline/assets/flowchart.md) in local mode with English output. Pass the resolved base, context files, optional focus, receipt directory, and any prepared metrics context. When both documents are absent, review uses the commit messages and diff.

```mermaid
flowchart TD
  n7(["7. Resolved review base and document selections"]):::start
  n7 --> n8{"8. Does this standalone run request --metrics?"}
  n8 -->|"Yes"| n8a["8a. Prepare the local diff context and measure design metrics"]:::hook
  n8 -->|"No"| n9[["9. Dispatch reviewer with local inputs · agent-pinned · background · serial"]]:::dispatch
  n8a --> n9
  n9 --> n10["10. Wait for the reviewer's completion notification"]
  n10 --> n11["11. Print verdict path, severity counts, skipped files, and pipeline summary"]
  n11 --> n12["12. Add a Scout task per documentation-standards file flag"]:::state
  n12 --> n13{"13. Does auto-review own the run?"}
  n13 -->|"No"| n13a(["13a. Return the verdict to the caller"])
  n13 -->|"Yes"| n14(["14. Print the done marker with the reviewed scope if known"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

These function names describe workflow actions. This pseudo-code is illustrative.

```python
def auto_review(args, caller):                                   # 1 ·
    base = args.base_ref
    if not base:                                                 # 2 ·
        base = run_resolve_base_ref()                             # 2a ·
        if not base:                                             # 2b ·
            base = ask_user_for_base_branch()                    # 2b1 ·

    if caller.is_quality_gate_leg():                             # 3 ·
        documents = caller.selected_documents                    # 3a ·
    else:
        candidates = find_top_level_specs_and_plans()            # 4 ·
        documents = []
        for kind in ("spec", "plan"):                             # 5 ·
            files = candidates.of_kind(kind)
            match len(files):                                    # 5a ·
                case 1:
                    documents.append(print_and_use(files[0]))    # 5a1 ·
                case 0:
                    report_missing_context_kind(kind)            # 5a2 ·
                case _:
                    choice = ask_for_numbered_selection(files)   # 5a3 ·
                    if choice == "cancel":
                        return abort_review()                    # 5a3a ·
                    documents.extend(resolve_selection(choice))  # 5a3b ·

    context = absolute_paths(documents) or "<none>"               # 6 ·
    return run_local_review(base, context, args, caller)          # 7 ·


def run_local_review(base, context, args, caller):
    prepared_context = None
    if not caller.is_quality_gate_leg() and args.metrics:        # 8 ·
        prepared_context = prepare_diff_and_measure_metrics(base) # 8a ·

    # 9 · Local mode, English. Pass caller focus unchanged and existing receipts when present.
    reviewer = dispatch_background_code_reviewer(
        base, context, caller.focus, args.check_run_dir or caller.receipts, prepared_context,
    )
    report = wait_for_completion_notification(reviewer)          # 10 ·
    report_verdict_path_counts_skips_and_summary(report)         # 11 ·
    # 12 · Each Scout names the file, issue, and a fix-or-skip prior.
    add_scout_per_flagged_file(report.doc_standards_flags)
    if not caller.auto_review_owns_run:                         # 13 ·
        return report.verdict_path                               # 13a ·
    print_done_marker(report.reviewed_scope_if_known)             # 14 ·
```
