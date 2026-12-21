---
words-budget: off
lines-budget: off
---

# Prepare review context

[Owning skill](../SKILL.md) defines the workflow.

## Glossary

- **Comparison start** is the first commit for this review's diff, either the merge base or the previous reviewed commit.

- **Prepared context** contains the exact diff, base rules, intent and evidence shared with all reviewers.

## Flowchart

~~~mermaid
flowchart TD
  prep["1. Prepare or accept pinned context"]:::start
  submit["2. Return the pinned context directory and availability records"]
  proof[["1a. Call /proof-review to prepare shared evidence"]]:::skill
  prep -->|"New context needs shared proof"| proof
  proof -->|"Prepared evidence"| submit
  prep -->|"Context ready"| submit
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
~~~

## Pseudo-code

~~~text
# 1. Prepare or accept pinned context
context = prepare_context(scope)
if context.is_new and shared_proof_required:
    context.proof = call proof-review (prepare)  # 1a

# 2. Return the reusable inputs to the caller
return context
~~~
