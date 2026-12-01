# Metrics review flow overview

Measure code metrics against a base, have a reviewer judge the records, and verify the verdict. The [owning skill](../SKILL.md) defines the workflow.

## Glossary

- **Agent-pinned, background, serial**. Configured model, asynchronous dispatch, one run at a time.

- **`--base-ref`** selects the Git branch, tag, or commit used as the comparison base. A standalone no-Git run measures edited files without a base.

- **Done marker** marks completion in a standalone run. A quality-gate leg leaves completion to its caller.

- **Judge coverage** verifies that the reviewer ruled on every measured record exactly once.

- **Run directory** holds the verdict and judge files. The main session ID keys the tool map so the reviewer can use the same inspection results.

- **Setup ask** reports a skipped test setup hook. The main session runs safe setup steps before the reviewer measures again.

- **Tool map**. An Explore agent records available measurement tools. Detectors select tools.

- **Tooling ask** reports a missing or failed metric tool or an undeclared language. A declared deferral scores as a failure.

- **Verdict and judge files**. The verdict explains results. The judge file lists individual decisions.

## Flowchart

### Overall flow

~~~mermaid
flowchart TD
  inputs["Resolve inputs and inspect measurement tools"]:::start --> measure["Measure and resolve tooling or setup failures"]
  measure -->|"Retry after tooling or setup fix"| measure
  measure --> report["Verify outputs and report the verdict"]
  report -->|"Standalone"| completed(["Mark run complete"])
  report -->|"Quality-gate leg"| returnResult(["Return result to caller"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

### Resolve inputs and inspect measurement tools

~~~mermaid
flowchart TD
  n1(["1. Invoke metrics-review or run the quality-gate metrics leg"]):::start
  n1 --> n2{"2. Did the caller provide inputs?"}
  n2 -->|"Yes"| n2a["2a. Use the supplied run directory, base, HEAD and session ID"] --> n3
  n2 -->|"No"| n2b["2b. Create a run directory and read the main session ID"]:::state
  n2b --> n2c{"2c. Git worktree available?"}
  n2c -->|"Yes"| n2c1["2c1. Resolve the base ref, asking if detection fails"]:::gate --> n3
  n2c -->|"No"| n2c2["2c2. Measure session-edited files and record unavailable Git checks"] --> n3
  n3{"3. Step 1 · Tool map lacks an entry for the repository and base?"}
  n3 -->|"Yes"| n3a["3a. Dispatch Explore inspector · agent-pinned · foreground · serial"]:::dispatch
  n3a --> n3b["3b. Verify cited lines and commit any justified detector fixes"]:::state --> n4
  n3 -->|"No"| n4(["4. Proceed to metrics measurement"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Measure and resolve tooling or setup failures

~~~mermaid
flowchart TD
  n5["5. Step 2 · Dispatch reviewer · agent-pinned · background · serial"]:::dispatch
  n5 -.->|"Write guard"| n5a["5a. Hook checks reviewer writes"]:::hook
  n5 --> n6{"6. Step 3 · Did the reviewer return a tooling ask?"}
  n6 -->|"Yes"| n6a["6a. Fix the tool, propose a language entry, or honor an explicit deferral"]
  n6a --> n6b["6b. Resume or dispatch reviewer again · agent-pinned · background · serial"]:::dispatch
  n6b --> n6
  n6 -->|"No"| n7{"7. Step 3 · Did the reviewer return a setup ask?"}
  n7 -->|"Yes"| n7a["7a. Run safe start and wait steps after checking headroom"]
  n7a --> n7b["7b. Dispatch reviewer with observations · agent-pinned · background · serial"]:::dispatch
  n7b --> n7c["7c. Tear down the resources started by the main session"]:::state
  n7c --> n7d{"7d. Coverage source still failing?"}
  n7d -->|"Yes"| n7d1["7d1. Score coverage as 0% and name the failed service or step"] --> n8
  n7d -->|"No"| n8
  n7 -->|"No"| n8(["8. Proceed to output checks"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Verify outputs and report the verdict

~~~mermaid
flowchart TD
  n9{"9. Step 4 · Required verdict and judge outputs usable?"}
  n9 -->|"No"| n9a["9a. Dispatch reviewer once more · agent-pinned · background · serial"]:::dispatch
  n9a --> n9b{"9b. Outputs still unusable?"}
  n9b -->|"Yes"| n9b1(["9b1. Report the failed metrics leg and reason"])
  n9b -->|"No"| n10
  n9 -->|"Yes"| n10{"10. Step 4 · Main verifies judge coverage successfully?"}:::hook
  n10 -->|"No"| n10a["10a. Dispatch reviewer with checker output · agent-pinned · background · serial"]:::dispatch
  n10a --> n10b{"10b. Judge coverage still fails?"}:::hook
  n10b -->|"Yes"| n9b1
  n10b -->|"No"| n11
  n10 -->|"Yes"| n11["11. Report verdict paths, counts, detector fixes, deferrals, and setup results"]
  n11 --> n12{"12. Standalone metrics review?"}
  n9b1 --> n12
  n12 -->|"Yes"| n13(["13. Print the metrics-review done marker"])
  n12 -->|"No"| n12a(["12a. Return result to the calling skill"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

## Pseudo-code

Function names represent orchestrator actions. Numbered comments match nodes in the flowchart.

~~~python
def metrics_review(base_ref_arg=None, pushed=None):              # 1 ·
    if pushed:                                                  # 2 ·
        inputs = use_pushed_inputs(pushed)                       # 2a ·
    else:
        inputs = create_run_and_read_session_id()                # 2b ·
        if in_git_worktree():                                   # 2c ·
            inputs.base_ref = resolve_base_or_ask(base_ref_arg)  # 2c1 ·
        else:
            inputs = use_edited_files_without_git(inputs)       # 2c2 ·
    if tool_map_lacks_entry(inputs):                             # 3 · Step 1
        report = dispatch_inspector(inputs)                     # 3a ·
        # 3b · Record verified detector changes and include the inspector report in the prompt.
        inputs.inspection = verify_report_and_commit_detector_fixes(report)

    lens = measure_and_handle_asks(inputs)                       # 4 ·
    result = verify_outputs(lens, inputs)                        # 8 ·
    if result.usable:
        report_verdict_and_setup_results(result)                 # 11 ·
    if pushed:                                                   # 12 ·
        return result                                            # 12a ·
    emit_done_marker(result.known_commit_range)                  # 13 ·


def measure_and_handle_asks(inputs):
    # 5 · Step 2 · Tell the reviewer that /tmp is writable for compaction recovery.
    lens = dispatch_code_reviewer(inputs)
    # 5a · check-reviewer-writes enforces write scope during measurement.
    while lens.tooling_ask:                                      # 6 · Step 3
        # 6a · Explicitly deferred asks score as failures. An undeclared language earns a proposal.
        action = resolve_tooling_ask(lens.tooling_ask)
        lens = resume_or_redispatch(lens, action)                # 6b ·
    if lens.setup_ask:                                           # 7 · Step 3
        started = run_safe_start_and_wait_steps(lens.setup_ask)  # 7a ·
        lens = redispatch_with_setup_observations(lens, started) # 7b ·
        teardown_started_resources(started)                      # 7c ·
        if lens.coverage_still_fails:                            # 7d ·
            record_zero_coverage_and_reason(lens)                # 7d1 ·
    return lens


def verify_outputs(lens, inputs):
    # 9 · Step 4 · Check the single no-Git verdict where applicable.
    if not outputs_usable(inputs):
        lens = redispatch_once(lens)                             # 9a ·
        if not outputs_usable(inputs):                          # 9b ·
            return report_failed_leg("unusable outputs")         # 9b1 ·
    if not main_checks_judge_coverage(inputs):                   # 10 · Step 4
        lens = redispatch_with_checker_output(lens)              # 10a ·
        if not main_checks_judge_coverage(inputs):               # 10b ·
            return report_failed_leg("judge coverage failed")   # 9b1 ·
    return usable_result(lens, inputs)
~~~
