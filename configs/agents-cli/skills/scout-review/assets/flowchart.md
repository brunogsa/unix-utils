---
words-budget: off
lines-budget: off
---

# Scout review flow

Scout review evaluates pending Scouts against the reviewed change. The [owning skill](../SKILL.md) defines the workflow. Numbered pseudo-code comments match the diagram node IDs.

## Glossary

- **In-goal Scout** records a regression or an inherited defect whose fix advances the goal of the reviewed change.

- **Scout snapshot** copies pending Scouts from the active session's tasklist.

- **Verdict** records actionable in-goal findings that still reproduce.

## Flowchart

Standalone runs use the [review preparation flow](../../../internal-skills/prepare-review-context/SKILL.md).

~~~mermaid
flowchart TD
  n1["1. Receive a Scout review request"]:::start
  n2{"2. Did the caller prepare the review and its Scout snapshot?"}:::gate
  n2a["2a. Use prepare-review-context to prepare the reviewed changes and intent"]:::skill
  n2b["2b. Export pending Scouts from the current CLI's tasklist"]:::hook
  n3{"3. Is the Scout snapshot ready and nonempty?"}:::gate
  n3a["3a. Report the empty or missing tasklist, or the export failure"]
  n4["4. Compare each relevant Scout against the pinned base before filtering by goal"]:::dispatch
  n4a["4a. Report regressions and in-goal inherited defects separately. Keep inherited tasks pending"]:::state
  n5{"5. Did the reviewer write both output files?"}:::gate
  n5a["5a. Report the missing output as a failed Scout review"]
  n6["6. Return the verdict, classification, and counts"]:::state

  n1 --> n2
  n2 -->|"Already prepared"| n3
  n2 -->|"Standalone"| n2a --> n2b --> n3
  n3 -->|"Empty, missing, or failed"| n3a
  n3 -->|"Ready"| n4 --> n4a --> n5
  n5 -->|"Output missing"| n5a
  n5 -->|"Both files ready"| n6

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

## Pseudo-code

Function names represent orchestrator actions.

```python
def scout_review(request):  # 1
    if request.has_prepared_review:  # 2
        review, snapshot = request.review, request.scout_snapshot
    else:
        review = prepare_review_context(request)  # 2a
        snapshot = export_pending_scouts(request.vendor, request.session_id)  # 2b
    if not snapshot.ready_and_nonempty:  # 3
        return report_snapshot_outcome(snapshot)  # 3a
    evidence = compare_relevant_scouts_with_base(review, snapshot)  # 4
    results = report_deltas_and_classify_inherited(evidence, review.intent)  # 4a
    if not results.has_both_output_files:  # 5
        return report_missing_output(results)  # 5a
    return report_verdict_and_counts(results)  # 6
```
