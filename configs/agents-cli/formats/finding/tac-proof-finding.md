# TAC proof finding

A proof finding identifies a gap in the evidence for a [testable acceptance criterion](../tac.md) (TAC) on another person's PR.

The PR author chooses the proof. State the gap and let the user decide whether to raise it.

```markdown
### N. 🔴 [Important] NOT PROVEN - <TAC title>

- **TAC:** > <the TAC text, quoted in full>

- **Actual Evidence Score:** <N>/7 or unassessed - <reviewed evidence, SHA and artifact link, or reason unavailable>

- **Planned Evidence Score:** <M>/7 - <quoted plan method, when available>

- **Required Score:** <R>/7 - <reviewed category and requirement>

- **Your call:** keep the available evidence or ask the author for <the concrete missing observation>.
```

- Quote the TAC itself. A reader without the spec cannot look up a `UTAC-<n>` or `DTAC-<n>` ID.

- Each score cites the proof scale. Omit the Planned Evidence Score line when no plan is available.

- The actual score and its evidence match the independent assessment. The score is `unassessed` if the available evidence cannot establish it.
  - Use the Important `NOT PROVEN` heading when the actual score falls below the requirement or remains unassessed. This applies even if the author decides against adding proof.

  - Use `### N. 🟡 [Recommended] Proof below plan - <TAC title>` when the actual score meets the requirement but falls short of the plan.
    - List agreed `PENDING AFTER DEPLOY` items separately. Name who will check each one and when.

- Never phrase the finding as a demand. Keep both options open until the user decides whether accepting a lower score is worth the trade-off.
