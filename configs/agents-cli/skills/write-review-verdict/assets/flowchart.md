---
words-budget: off
lines-budget: off
---

# Write a review verdict

The [skill entrypoint](../SKILL.md) defines this procedure. The pseudo-code comments identify the corresponding diagram nodes.

## Glossary

The pinned scope fixes which versions of the code to compare and which evidence reviewers may use to assess a proposed finding.

## Flowchart

```mermaid
flowchart TB
    n1{"1. Request for grammar or evaluation rubric only?"}
    n1 -->|"Yes"| n1a["1a. Return the applicable contract"]
    n1 -->|"No"| n2["2. Evaluate candidate findings against pinned code and evidence"]
    n2 --> n3["3. Write the requested verdict, including an explicit empty result"]
    n3 --> n4["4. Return the path, count and evidence gaps"]
```

## Pseudo-code

The function names describe what the agent running the review does.

```python
if request.format_or_rubric_only:  # 1 ·
    return requested_contract(request)  # 1a ·
findings, reasons, gaps = evaluate(scope, candidates, evidence)  # 2 ·
write_report(path, variant, findings, reasons)  # 3 ·
return path, len(findings), gaps  # 4 ·
```
