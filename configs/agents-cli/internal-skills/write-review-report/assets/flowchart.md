---
words-budget: off
lines-budget: off
---

# Write a review report

The [skill entrypoint](../SKILL.md) defines this procedure. The pseudo-code comments identify the corresponding diagram nodes.

Follow [report validation](../../validate-review-report/SKILL.md) to check the written report.

## Glossary

The pinned scope fixes which versions of the code to compare and which evidence reviewers may use to assess a proposed finding.

## Flowchart

```mermaid
flowchart TB
    n1{"1. Request for grammar or evaluation rubric only?"}
    n1 -->|"Yes"| n1a["1a. Return the applicable contract"]
    n1 -->|"No"| n2["2. Evaluate candidate findings against pinned code and evidence"]
    n2 --> n3["3. Write the requested report, including an explicit empty result"]
    n3 --> n4["4. Follow validate-review-report on the written report"]:::skill
    n4 --> n5{"5. Passed?"}:::gate
    n5 -->|"No"| n5a{"5a. First check with correctable violations?"}:::gate
    n5a -->|"Yes"| n5b["5b. Revise the flagged text or JSON examples"]
    n5b --> n4
    n5a -->|"No"| n5c["5c. Return failure and diagnostics"]
    n5 -->|"Yes"| n6["6. Return the validated path, count and evidence gaps"]
    classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
    classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
```

## Pseudo-code

The function names describe what the agent running the review does.

```python
if request.format_or_rubric_only:  # 1 ·
    return requested_contract(request)  # 1a ·
findings, reasons, gaps = evaluate(scope, candidates, evidence)  # 2 ·
write_report(path, variant, findings, reasons)  # 3 ·
for attempt in (1, 2):
    result = follow_helper("../../validate-review-report/SKILL.md", path)  # 4 ·
    if result.passed:  # 5 ·
        break
    if attempt == 2 or not can_correct(result):  # 5a ·
        return result.failure, result.diagnostics  # 5c ·
    correct_flagged_text_or_json(path, result)  # 5b ·
return path, len(findings), gaps  # 6 ·
```
