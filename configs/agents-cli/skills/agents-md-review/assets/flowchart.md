---
words-budget: off
lines-budget: off
---

# Repository instruction review

The diagram and pseudo-code show the same workflow. Pseudo-code comments use the diagram's node IDs. [Skill instructions](../SKILL.md) govern execution.

## Glossary

- **Base rules** are repository instructions in force at the merge base, listed by the paths they govern.

- **Prepared context** includes the shared diff, changed paths, exact commit IDs and applicable base rules.

- **Reviewed commit** is the revision that contains the proposed changes.

## Flowchart

The [prepare-review-context flowchart](../../prepare-review-context/SKILL.md) shows how to prepare the shared comparison.

Follow [report validation](../../../internal-skills/validate-review-report/SKILL.md) to check the written report.

```mermaid
flowchart TD
  n1(["1. Start an instruction review"]):::start
  n2{"2. Step 1 · Did the caller supply prepared context?"}:::gate
  n2a["2a. Pin revisions and run /prepare-review-context to prepare the comparison"]:::skill
  n3{"3. Is the context complete and for this comparison?"}:::gate
  n3a(["3a. Report preparation failure and stop"])
  n4["4. Step 2 · Check the diff against applicable base rules"]
  n5{"5. Did an instruction file change?"}:::gate
  n5a["5a. Load /agents-md-standards for the instruction rubric"]:::skill
  n5b["5b. Compare old and proposed instructions, including reachability"]
  n6["6. Step 3 · Write the verdict with findings or an explicit clean result"]:::state
  n7{"7. Is this a standalone review?"}:::gate
  n7a["7a. Follow validate-review-report"]:::skill
  n8(["8. Return the verdict path and count"])

  n1 --> n2
  n2 -->|No| n2a
  n2 -->|Yes| n3
  n2a --> n3
  n3 -->|No| n3a
  n3 -->|Yes| n4
  n4 --> n5
  n5 -->|Yes| n5a
  n5a --> n5b
  n5b --> n6
  n5 -->|No| n6
  n6 --> n7
  n7 -->|Yes| n7a
  n7a --> n8
  n7 -->|No| n8

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fff7ed,stroke:#c2410c,stroke-width:2px
  classDef state fill:#ecfdf5,stroke:#059669,stroke-width:2px
  classDef skill fill:#f5f3ff,stroke:#7c3aed,stroke-width:2px
```

## Pseudo-code

Each function describes an action the orchestrator takes. You cannot run this pseudo-code.

```python
# 1. Start the instruction review.
def review_instructions(prepared_context, standalone):
    # 2. Step 1 · Check for caller-supplied context.
    if prepared_context is None:
        # 2a. Pin the revisions and run /prepare-review-context.
        prepared_context = prepare_with_review_common(resolve_revisions())

    # 3. Confirm the prepared comparison matches the requested scope.
    if not context_matches_review(prepared_context):
        # 3a. Stop with a preparation error.
        return report_preparation_failure()

    # 4. Step 2 · Check base-rule compliance.
    findings = check_base_rules(prepared_context)

    # 5. Check whether the diff changes an instruction file.
    if has_instruction_changes(prepared_context):
        # 5a. Load /agents-md-standards.
        standards = load_agents_md_standards()
        # 5b. Review instruction changes and client reachability.
        findings += audit_instruction_changes(prepared_context, standards)

    # 6. Step 3 · Write findings or the explicit clean outcome.
    verdict = write_verdict(findings)

    # 7. Check whether this is a standalone review.
    if standalone:
        # 7a. Follow validate-review-report.
        verdict = follow_helper("../../../internal-skills/validate-review-report/SKILL.md", verdict)

    # 8. Return the verdict path and finding count.
    return verdict.path, verdict.count
```
