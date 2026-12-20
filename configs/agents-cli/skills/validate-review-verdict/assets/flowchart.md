---
words-budget: off
lines-budget: off
---

# Validate a review verdict

The [skill entrypoint](../SKILL.md) defines this procedure. The pseudo-code comments identify the corresponding diagram nodes.

## Glossary

A routed finding is a JSON object with the comment body and target path prepared for a GitHub review.

## Flowchart

```mermaid
flowchart TB
    n1[["1. Get the finding contract from write-review-verdict"]]
    n1 --> n2{"2. Which artifact did the caller supply?"}
    n2 -->|"Standard Markdown or routed JSON"| n2a["2a. Check finding bodies with the matching command mode"]
    n2 -->|"Posted threads or planned tests"| nf["Check formatting with --format-only"]
    nf --> n2b["2b. Check variant fields against their source evidence"]
    n2a -->|"Merged planned-test bodies"| n2b
    n2a --> n3["3. Return diagnostics and any checker status without writing"]
    n2b --> n3
```

## Pseudo-code

The function names represent the orchestrator's actions.

```python
grammar = get_finding_contract(variant)  # 1 ·
match variant:  # 2 ·
    case 'standard' | 'merged' | 'json':
        diagnostics, status = check_finding_bodies(path, variant)  # 2a ·
        if merged_planned_tests(path, variant):
            diagnostics.extend(check_variant_fields(path, grammar))  # 2b ·
    case 'posted-threads' | 'planned-tests':
        diagnostics, status = check_finding_bodies(path, '--format-only')
        diagnostics.extend(check_variant_fields(path, grammar))  # 2b ·
return report(path, diagnostics, status_if_run())  # 3 ·
```
