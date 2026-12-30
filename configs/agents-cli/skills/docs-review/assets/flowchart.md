---
words-budget: off
lines-budget: off
---

# Documentation and logging review flowchart

The [skill instructions](../SKILL.md) define the workflow. Numbered pseudo-code comments match the diagram nodes.

## Glossary

- The **keep-list** gives the reasons you may keep a source comment.

- **Prepared context** includes the exact diff selected for review and the shared evidence the coordinator supplies.

- **Verdict** is the Markdown report at the assigned output path.

## Flowchart

See [review preparation](../../prepare-review-context/SKILL.md) and [report writing](../../../internal-skills/write-review-report/SKILL.md).

```mermaid
flowchart TD
  n1(["1. Request documentation and logging review"]):::start
  n2{"2. Step 1 · Caller assigned a review leg?"}
  n2a["2a. Run /prepare-review-context for the comparison and report path"]:::skill
  n2b["2b. Coordinate shared evidence for the pinned diff"]
  n2c["2c. Dispatch reviewer · agent-pinned · background · serial"]:::dispatch
  n2d(["2d. Return the validated result or failure"])
  n3{"3. Inputs match the review scope and assigned output?"}
  n3a(["3a. Report invalid or missing inputs"])
  n4["4. Step 2 · Load /code-standards"]:::skill
  n5["5. Load /doc-standards"]:::skill
  n6["6. Load /code-comment-standards for changed comments and docstrings"]:::skill
  n7["7. Load /logging-standards for changed logs"]:::skill
  n8["8. Judge changed text and diagnostic context, then filter supplied formatting rows"]
  n9["9. Step 3 · Follow write-review-report and return the validated result or failure"]:::skill

  n1 --> n2
  n2 -->|"Standalone"| n2a
  n2a --> n2b
  n2b --> n2c
  n2c --> n2d
  n2 -->|"Assigned"| n3
  n3 -->|"No"| n3a
  n3 -->|"Yes"| n4
  n4 --> n5
  n5 --> n6
  n6 --> n7
  n7 --> n8
  n8 --> n9

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

## Pseudo-code

The function names describe what the coordinator does.

```python
def review(request):  # 1 · Request a review.
    if not request.is_assigned_leg():  # 2 · Step 1
        inputs = run_skill("prepare-review-context", request)  # 2a ·
        prepare_shared_evidence(inputs)  # 2b ·
        result = dispatch_reviewer(inputs)  # 2c ·
        return result  # 2d ·

    if not inputs_match_scope_and_output(request):  # 3 ·
        return report_invalid_inputs()  # 3a ·

    load_skill("code-standards")  # 4 · Step 2
    load_skill("doc-standards")  # 5 ·
    if request.changes_comments_or_docstrings():
        load_skill("code-comment-standards")  # 6 ·
    if request.changes_logs():
        load_skill("logging-standards")  # 7 ·
    findings = judge_documentation_and_filter_comment_format_rows(request)  # 8 ·
    return follow_helper("../../../internal-skills/write-review-report/SKILL.md", findings, request.verdict_path)  # 9 · Step 3
```
