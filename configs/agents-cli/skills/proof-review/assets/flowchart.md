---
words-budget: off
lines-budget: off
---

# Proof review workflow

The [skill steps](../SKILL.md) govern execution. The pseudo-code comments match the numbered diagram nodes.

## Glossary

- **Baseline** is proof collected at the reviewed change's merge base. A matching failure shows that it predates the change.

- **Inventory** is the list of required checks and their receipts, CI evidence, or reasons the proof is unavailable.

- A **receipt** records the exact checkout, command, scope, environment, exit status and full log for one check.

## Flowchart

### Prepare and review proof

~~~mermaid
flowchart TD
  n1["1. Start /proof-review"]:::start
  n2{"2. Caller supplied pinned scope and risk?"}:::gate
  n2a["2a. Use prepare-review-context to pin scope"]:::skill
  n2b["2b. Run /rate-change-risk"]:::skill
  n3["3. List declared checks and tier-required proof"]
  n4{"4. Reviewing a GitHub PR?"}:::gate
  n4a{"4a. Pinned CI evidence leaves an eligible gap?"}:::gate
  n4b["4b. Run affected tests with independent fixtures in a separate clone"]:::hook
  n5["5. Run focused checks first<br/>Reuse eligible proof and run remaining required checks once"]:::hook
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

[Review context](../../../internal-skills/prepare-review-context/SKILL.md). [Risk rating](../../rate-change-risk/SKILL.md). [Proof standards](../../proof-standards/SKILL.md).

### Run one check without a review

~~~mermaid
flowchart TD
  n12["12. Start /proof-review check-once with the caller's exact inputs"]:::start
  n13["13. Apply /proof-standards and the caller's safety and resource limits"]:::skill
  n14["14. Run run-check-once.py to reuse or write a receipt and full log"]:::hook
  n15{"15. Valid receipt and log with no recorded problem?"}:::gate
  n15a["15a. Return unavailable with the reason and any evidence"]
  n16["16. Return passed for zero or failed otherwise, with exit code, paths and reuse flag"]
  n12 --> n13 -->|"Allowed"| n14 --> n15
  n13 -->|"Blocked"| n15a
  n15 -->|"No"| n15a
  n15 -->|"Yes"| n16

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

## Pseudo-code

The functions describe what the coordinator does. You cannot run them.

```python
# 1 · Start proof review
def proof_review(caller):
    # 2 · Use pinned inputs supplied by the caller
    review, risk = caller.review, caller.risk
    if not review or not risk:
        # 2a · Pin the scope through prepare-review-context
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
        # 5 · Run focused checks first and verify any earlier proof
        receipts = collect_required_local_proof_once(inventory, review)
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


def check_once(inputs):                                                # 12 ·
    if not safe_and_within_limits(inputs):                             # 13 ·
        return unavailable_with_reason(inputs)                         # 15a ·
    result = run_or_reuse_check(inputs)                                # 14 ·
    if not valid_receipt_and_log(result) or result.problem:            # 15 ·
        return unavailable_with_evidence(result)                       # 15a ·
    return report_check("passed" if result.exit_code == 0 else "failed", result)  # 16 ·
```
