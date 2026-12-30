---
words-budget: off
lines-budget: off
---

# Testing review flowchart

The [skill instructions](../SKILL.md) define the workflow. Numbered pseudo-code comments match the diagram nodes.

## Glossary

- **Behavioral coverage** describes which scenarios a test can tell apart by their results.

- **Planned test** is a test the plan names. The compare-plan-and-tests skill checks that it exists.

- **Prepared context** is the diff for the specified revisions and shared evidence supplied by the coordinator.

- **Verdict** is the Markdown report at the assigned output path.

## Flowchart

See [review preparation](../../prepare-review-context/SKILL.md) and [report writing](../../../internal-skills/write-review-report/SKILL.md).

```mermaid
flowchart TD
  n1(["1. Request testing review or assertion evidence"]):::start
  n2{"2. Step 1 · Request type?"}:::gate
  n2a["2a. Run /prepare-review-context and coordinate shared evidence"]:::skill
  n2b{"2b. Changed test files present in the snapshot?"}:::gate
  n2b1["2b1. Dispatch worker once for assertion-lens.txt · inherited model and effort · background · serial"]:::dispatch
  n2c{"2c. Evidence only?"}:::gate
  n2c1(["2c1. Return path, failure or reason to skip"])
  n2d["2d. Dispatch reviewer with prepared evidence · agent-pinned · background · serial"]:::dispatch
  n2e(["2e. Return the validated result or failure"])
  n3{"3. Inputs match the review scope and assigned output?"}:::gate
  n3a(["3a. Report invalid or missing inputs"])
  n4["4. Step 2 · Load /code-standards"]:::skill
  n5["5. Load /test-standards"]:::skill
  n6["6. Judge each flag, test quality and coverage against the source"]
  n7["7. Step 3 · Follow write-review-report and return the validated result or failure"]:::skill

  n1 --> n2
  n2 -->|"Standalone"| n2a
  n2a --> n2b
  n2 -->|"Evidence only"| n2b
  n2b -->|"Yes"| n2b1
  n2b1 --> n2c
  n2b -->|"No"| n2c
  n2c -->|"Yes"| n2c1
  n2c -->|"No"| n2d
  n2d --> n2e
  n2 -->|"Assigned"| n3
  n3 -->|"No"| n3a
  n3 -->|"Yes"| n4
  n4 --> n5
  n5 --> n6
  n6 --> n7

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
```

## Pseudo-code

Function names describe what the coordinator does.

```python
def review(request):  # 1 · Request a review.
    if not request.is_assigned_leg():  # 2 · Step 1
        inputs = request.inputs
        if request.standalone:
            inputs = prepare_context_and_shared_evidence(request)  # 2a ·
        if changed_tests_present(inputs):  # 2b ·
            inputs.assertions = dispatch_assertion_worker_once(inputs)  # 2b1 ·
        else:
            inputs.assertions = "No changed test files to scan"
        if request.evidence_only:  # 2c ·
            return inputs.assertions  # 2c1 ·
        result = dispatch_reviewer(inputs)  # 2d ·
        return result  # 2e ·

    if not inputs_match_scope_and_output(request):  # 3 ·
        return report_invalid_inputs()  # 3a ·

    load_skill("code-standards")  # 4 · Step 2
    load_skill("test-standards")  # 5 ·
    findings = judge_flags_tests_and_coverage(request)  # 6 ·
    return follow_helper("../../../internal-skills/write-review-report/SKILL.md", findings, request.verdict_path)  # 7 · Step 3
```
