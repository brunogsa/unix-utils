---
words-budget: off
lines-budget: off
---

# Proof review workflow

The [skill steps](../SKILL.md) govern execution. The pseudo-code comments match the numbered diagram nodes.

## Glossary

- **Baseline** is proof collected at the reviewed change's merge base. Matching failure evidence allows an existing failure to be identified.

- **Inventory** is the list of required checks and their receipts, CI evidence, or reasons the proof is unavailable.

- **Receipt** records one check's pinned checkout, command, scope, environment, exit status, and full log.

## Flowchart

~~~mermaid
flowchart TD
  n1["1. Start /proof-review"]:::start
  n2{"2. Caller supplied pinned scope and risk?"}:::gate
  n2a["2a. Run /prepare-review-context to pin scope"]:::skill
  n2b["2b. Run /rate-change-risk"]:::skill
  n3["3. List declared checks and tier-required proof"]
  n4{"4. Reviewing a GitHub PR?"}:::gate
  n4a{"4a. Pinned CI evidence leaves an eligible gap?"}:::gate
  n4b["4b. Run affected tests with independent fixtures in a separate clone"]:::hook
  n5["5. Execute each distinct local check once"]:::hook
  n6{"6. Comparable baseline required?"}:::gate
  n6a["6a. Record one baseline receipt per red check"]:::hook
  n7["7. Finish the shared proof inventory"]:::state
  n8["8. Dispatch reviewer with prepared inputs<br/>agent-pinned · parallel when repeated · background"]:::dispatch
  n9["9. Load /proof-standards"]:::skill
  n10["10. Judge proof and write findings and evidence section"]
  n11["11. Return verified report paths to the coordinator"]:::state
  n1 --> n2
  n2 -->|Yes| n3
  n2 -->|No| n2a --> n2b --> n3
  n3 --> n4
  n4 -->|Yes| n4a
  n4a -->|Yes| n4b --> n6
  n4a -->|No| n7
  n4 -->|No| n5 --> n6
  n6 -->|Yes| n6a --> n7
  n6 -->|No| n7
  n7 --> n8 --> n9 --> n10 --> n11

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

[Review context](../../prepare-review-context/SKILL.md). [Risk rating](../../rate-change-risk/SKILL.md). [Proof standards](../../proof-standards/SKILL.md).

## Pseudo-code

Functions stand for orchestrator actions and are not runnable APIs.

```python
# 1 · Start proof review
def proof_review(caller):
    # 2 · Use pinned inputs supplied by the caller
    review, risk = caller.review, caller.risk
    if not review or not risk:
        # 2a · Pin the scope through /prepare-review-context
        review = review_common(caller)
        # 2b · Classify risk through /rate-change-risk
        risk = review_risk(review)
    # 3 · List the checks and tier-required proof
    inventory = list_proof_requirements(review, risk)
    # 4 · Choose GitHub PR or local checkout
    if review.is_github_pr:
        # 4a · Verify pinned CI evidence and check for an eligible gap
        add_pinned_ci_evidence(inventory, review)
        if has_eligible_gap(inventory, risk):
            # 4b · Run affected tests with independent fixtures
            receipts = collect_targeted_pr_receipts(inventory, review)
            # 6 · Check baseline when needed, preferring CI
            if requires_baseline(inventory, receipts):
                add_baseline_receipts(inventory, review, receipts)  # 6a ·
    else:
        # 5 · Execute each distinct local check once
        receipts = collect_local_receipts(inventory, review)
        # 6 · Determine whether a comparable baseline is required
        if requires_baseline(inventory, receipts):
            # 6a · Record one baseline receipt per red check
            add_baseline_receipts(inventory, review, receipts)
    # 7 · Finish the shared proof inventory before dispatch
    publish_inventory(inventory)
    # 8 · Dispatch reviewer with prepared inputs
    reports = dispatch_reviewers(inventory, risk)
    # 11 · Verify report files and return their paths
    return verify_reports(reports)


def judge_prepared_proof(inventory, risk):
    # 9 · Load /proof-standards
    standards = load_evidence_standards()
    # 10 · Judge the prepared proof and write findings and evidence section
    return write_proof_report(inventory, risk, standards)
```
