---
words-budget: off
lines-budget: off
---

# Prepare review context

The [skill instructions](../SKILL.md) take precedence. Numbered pseudo-code comments match the diagram nodes.

## Glossary

- **Comparison start** is the first commit for this review's diff, either the merge base or the previous reviewed commit.

- **Prepared context** contains the exact diff, base rules, intent and evidence shared with all reviewers.

## Flowchart

```mermaid
flowchart TD
  n1(["1. Request a pinned comparison"]):::start
  n1 --> n2{"2. Context supplied?"}:::gate
  n2 -->|"Yes"| n2a["2a. Check repository, comparison and working-tree policy against receipts"]
  n2a --> n2b(["2b. Return existing paths and any missing or mismatched inputs"])
  n2 -->|"No"| n3["3. Step 1 · Resolve the base, comparison start and reviewed commit"]
  n3 --> n4{"4. Base only?"}:::gate
  n4 -->|"Yes"| n4a(["4a. Return the base, merge base and reviewed commit"])
  n4 -->|"No"| n5["5. Choose report path and run prepare-review-context.py for the pinned scope"]:::hook
  n5 --> n6(["6. Return paths and missing inputs before the coordinator prepares evidence"])
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#ffedd5,stroke:#ea580c,stroke-width:2px
```

## Pseudo-code

Function names describe what the coordinator does.

```python
def prepare(request):  # 1 ·
    if request.context:  # 2 ·
        issues = compare_receipts_with_scope(request)  # 2a ·
        return request.context, request.report_path, issues  # 2b ·
    scope = resolve_scope(request)  # 3 · Step 1
    if request.base_only:  # 4 ·
        return scope.base, scope.merge_base, scope.reviewed_commit  # 4a ·
    context, path, issues = prepare_comparison(scope, request.report_path)  # 5 ·
    return context, path, issues  # 6 ·
```
