# Shared review workflow

[Owning skill](../SKILL.md) defines the workflow.

## Glossary

- **Comparison start** is the first commit for this review's diff, either the merge base or the previous reviewed commit.

- **Prepared context** is the pinned diff, base rules, intent, and evidence shared with every leg.

## Flowchart

~~~mermaid
flowchart TD
  prep["1. Prepare or accept pinned context"]:::start
  submit["2. Caller dispatches review legs"]
  proof[["1a. Call /proof-review to prepare shared evidence"]]:::skill
  validate["3. Validate and deduplicate returned findings"]
  prep -->|"Shared proof required"| proof
  proof -->|"Prepared evidence"| submit
  prep -->|"Context ready"| submit
  submit -->|"Review verdicts"| validate
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
~~~

## Pseudo-code

~~~text
# 1. Prepare or accept pinned context
context = prepare_context(scope)
if shared_proof_required:
    context.proof = call proof-review (prepare)  # 1a

# 2. Caller dispatches review legs
verdicts = caller.dispatch(context)

# 3. Validate and deduplicate returned findings
return validate_and_deduplicate(verdicts, context)
~~~
