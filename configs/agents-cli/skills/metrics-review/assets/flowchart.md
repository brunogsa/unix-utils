---
words-budget: off
lines-budget: off
---

# Metrics review flow

The [owning skill](../SKILL.md) defines the workflow. Numbered comments match diagram nodes. The coordinator prepares results before the reviewer reads them.

## Glossary

- **Change coupling** flags a file that often changed alongside one in this diff. It is advisory.

- **Judge coverage** checks that the reviewer accepted or dismissed each numeric record exactly once.

- **Prepared inputs** include the diff for the reviewed revisions, measurement report or reason it is unavailable, and the coupling result.

- **Setup ask** records a coverage run blocked by a skipped setup hook.

- **Source-only measurements** cover every declared metric. Coverage and CRAP use only imported LCOV reports. During a quality gate, proof review runs tests, lint checks and builds.

- **Mutation** checks whether tests catch deliberate code changes. It runs only in trusted quality gates with confirmed Medium or High risk.

  All eligible files share one time limit, 240 seconds at Medium risk or 480 at High risk. The gate ranks files by impact across languages. `--mutation-budget` can lower the limit.

  Report policy exemptions, work skipped for lack of time, surviving mutants and tool errors separately. Skips due to time are advisory.

- **Hard records** block a commit when a limit is exceeded. They cover function limits, dead code, unused code, dependency direction and type errors.

- **Soft records** require a reviewer’s decision but never block a commit. They cover duplication, type casts and mutation.

- **Static performance** review uses the diff and source to assess what the code does on busy paths.

- **Tool map** records the measurement tools available for the repository and base.

## Flowchart

### Prepare before dispatch

[Proof review](../../proof-review/SKILL.md) runs repository checks during a quality gate.

~~~mermaid
flowchart TD
  n1(["1. Start metrics review with a local or supplied scope"]):::start
  n1 --> n2{"2. PR, quality gate, or source-only?"}:::gate
  n2 -->|"Yes"| n2a["2a. Measure source with verified coverage and supplied gate decision and ranking"]
  n2a --> n2b["2b. Record omitted measurements"]:::state
  n2 -->|"No"| n3{"3. Tool map available?"}:::gate
  n3 -->|"No"| n3a["3a. Dispatch Explore inspector · agent-pinned · foreground · serial"]:::dispatch
  n3a --> n3b["3b. Verify and report detector gaps"]
  n3 -->|"Yes"| n4
  n3b --> n4["4. Resolve layer map from base when available"]
  n4 --> n5["5. Measure under the shared command lock"]
  n5 --> n6{"6. Tool or setup failure can be repaired?"}:::gate
  n6 -->|"Yes"| n6a["6a. Repair tools or setup, then refresh under changed conditions"]
  n6a --> n5
  n6 -->|"No"| n7{"7. Is the scope in Git?"}:::gate
  n2b --> n7
  n7 -->|"Yes"| n7a["7a. Run read-only change coupling once"]:::hook
  n7 -->|"No"| n7b["7b. Record coupling unavailable outside Git"]:::state
  n7a --> n8["8. Save and hand off prepared inputs"]:::state
  n7b --> n8

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Judge and report

~~~mermaid
flowchart TD
  n9["9. Dispatch reviewer with prepared inputs · agent-pinned · background · serial"]:::dispatch
  n9 --> n10["10. Review static performance and rule on measured records"]
  n10 --> n11{"11. Verdict and required judge coverage pass?"}:::gate
  n11 -->|"No"| n11a["11a. Retry reviewer once with the same prepared inputs"]:::dispatch
  n11a --> n11b{"11b. Retry output passes?"}:::gate
  n11b -->|"No"| n11b1["11b1. Write a local failure report and keep the leg failed"]
  n11 -->|"Yes"| n12
  n11b -->|"Yes"| n12["12. Finalize and verify local check results in the verified verdict or failure report"]
  n11b1 --> n12
  n12 --> n13{"13. Standalone run?"}:::gate
  n13 -->|"Yes"| n13a(["13a. Print the standalone done marker"])
  n13 -->|"No"| n14(["14. Return findings and status to the caller"])

  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
~~~

## Pseudo-code

Function names describe what the coordinator does.

~~~python
def prepare_metrics(supplied_scope=None):
    scope = resolve_or_accept_scope(supplied_scope)                # 1 ·
    if scope.source_only:                                         # 2 ·
        measurements = measure_source_with_verified_gate_inputs(scope)  # 2a ·
        record_omitted_measurements(measurements)                  # 2b ·
    else:
        if not tool_map_available(scope):                          # 3 ·
            report = dispatch_explore_inspector(scope)             # 3a ·
            verify_and_report_detector_gaps(report)                # 3b ·
        layers = resolve_layers_at_base(scope)                     # 4 ·
        measurements = measure_under_lock(scope, layers)          # 5 ·
        while can_repair_tool_or_setup(measurements):              # 6 ·
            repair_tool_or_setup_and_record_new_conditions()      # 6a ·
            measurements = measure_under_lock(scope, layers)      # 5 ·
        tear_down_started_setup_and_save_failures(measurements)

    if scope.in_git:                                               # 7 ·
        coupling = scan_coupling_once(scope)                       # 7a ·
    else:
        coupling = record_coupling_unavailable()                   # 7b ·
    return save_prepared_inputs(scope, measurements, coupling)      # 8 ·


def judge_metrics(inputs, standalone):
    judgment = dispatch_reviewer(inputs)                          # 9 ·
    reports = read_static_findings_and_measured_rulings(judgment)  # 10 ·
    if not outputs_and_required_coverage_pass(reports):            # 11 ·
        reports = retry_reviewer_once(inputs)                      # 11a ·
        if not outputs_and_required_coverage_pass(reports):        # 11b ·
            reports = write_failure_report(inputs, reports)        # 11b1 ·
    finalize_and_verify_local_checks(reports, inputs)              # 12 ·
    report_results_with_advisory_coupling(reports, inputs)         # 12 ·

    if standalone:                                                 # 13 ·
        emit_done_marker(inputs.scope)                            # 13a ·
    else:
        return reports                                             # 14 ·
~~~
