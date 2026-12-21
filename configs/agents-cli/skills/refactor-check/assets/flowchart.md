---
words-budget: off
lines-budget: off
---

# Refactor Check flow

Find ways to simplify changed code without changing its behavior. The [owning skill](../SKILL.md) defines the workflow. Numbered pseudo-code comments match diagram node IDs.

## Glossary

- **`--base-ref`** selects the comparison base for a standalone run.

- **`--metrics`** measures committed changes for a standalone run. Gate runs reuse the coordinator's measurements.

- **Prepared review** provides the diff, rules, measurements if available, and output path to the worker.

- **Scout** records where the repository follows a different convention so someone can review those cases later.

- **Verdict** is the full findings file. [Address-verdicts](../../address-verdicts/SKILL.md) applies selected findings in a separate run.

## Flowchart

```mermaid
flowchart TD
  n1(["1. Start /refactor-check"]):::start
  n2{"2. Caller supplied prepared inputs?"}
  n2a["2a. Receive pinned diff, rules, measurements, and output path"]
  n3["3. Step 1 · Prepare comparison and working-tree scope"]:::hook
  n4{"4. Preparation produced changed paths?"}
  n4a(["4a. Report the reason and stop"])
  n5{"5. Metrics requested?"}
  n5a["5a. Measure committed changes once"]:::hook
  n6["6. Resolve layer evidence and reserve a verdict path"]:::state
  n7["7. Step 2 · Dispatch reviewer (agent-pinned · serial · background)"]:::dispatch
  n8["8. Review changed structure and write the verdict"]:::state
  n9{"9. Step 3 · Standalone run?"}
  n9a(["9a. Return verdict and Scouts to the coordinator"])
  n10{"10. Verdict present and nonempty?"}
  n10a(["10a. Report failed review"])
  n11(["11. Validate bodies, show verdict and index, and record Scouts"]):::state

  n1 --> n2
  n2 -->|"Yes"| n2a --> n8
  n2 -->|"No"| n3 --> n4
  n4 -->|"No"| n4a
  n4 -->|"Yes"| n5
  n5 -->|"Yes"| n5a --> n6
  n5 -->|"No"| n6
  n6 --> n7 --> n8 --> n9
  n9 -->|"No"| n9a
  n9 -->|"Yes"| n10
  n10 -->|"First missing or empty result"| n7
  n10 -->|"No, retry exhausted"| n10a
  n10 -->|"Yes"| n11

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```

## Pseudo-code

Function names represent orchestrator actions. Numbered comments refer to diagram nodes.

```python
def refactor_check(args, caller):  # 1 ·
    if caller.has_prepared_inputs:  # 2 ·
        inputs = caller.review_inputs()  # 2a ·
        result = review_structure_and_write_verdict(inputs)  # 8 ·
        # 9 · Prepared run returns to its coordinator.
        return result.verdict, result.scouts  # 9a ·

    inputs = prepare_standalone_scope(args.base_ref, args.paths)  # 3 · Step 1
    if not inputs.has_changed_paths:  # 4 ·
        return report_preparation_failure(inputs)  # 4a ·
    if args.metrics:  # 5 ·
        inputs.metrics = measure_committed_changes(inputs)  # 5a ·
    resolve_layer_evidence_and_reserve_verdict(inputs)  # 6 ·

    for attempt in range(2):
        result = dispatch_reviewer(inputs)  # 7 · Step 2, runs 8
        if result.verdict_available:  # 10 ·
            return validate_show_verdict_and_record_scouts(result)  # 11 ·
    return report_failed_review()  # 10a ·
```
