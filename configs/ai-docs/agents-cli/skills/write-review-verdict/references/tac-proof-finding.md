# TAC proof finding

Use this shape when a review of another person's PR finds a gap in the proof of a Testable Acceptance Criterion (TAC), a `#### UTAC-<n>` heading in the spec or plan, or a `#### DTAC-<n>` heading in the plan. The PR author owns the proof choice, so the finding states the gap and the user decides whether to raise it.

```markdown
### N. 🔴 [Important] NOT PROVEN - <TAC title>

- **TAC:** > <the TAC text, quoted in full>

- **Actual Evidence Score:** <N>/7 or unassessed - <proof-review's evidence, SHA and artifact link, or reason unavailable>

- **Planned Evidence Score:** <M>/7 - <quoted plan method, when available>

- **Required Score:** <R>/7 - <category and requirement from proof-review>

- **Your call:** keep the available evidence or ask the author for <the concrete missing observation>.
```

- Quote the TAC rather than naming it by its `UTAC-<n>` or `DTAC-<n>` id, because the reader of a posted comment may not have the spec open.

- Cite the [proof-standards](../../proof-standards/SKILL.md) scale for each score. Omit the Planned Evidence Score line when no plan is available.

- Copy the actual score and its evidence from proof-review. Use `unassessed` when proof-review cannot establish it.
  - Use the Important `NOT PROVEN` heading for items below the required score or with an unassessed actual score, regardless of whether the author chooses to add proof.

  - Use `### N. 🟡 [Recommended] Proof below plan - <TAC title>` when the actual score meets the requirement but falls short of the plan.
    - Keep agreed `PENDING AFTER DEPLOY` items distinct with their owner and timing.

- Never phrase the finding as a demand. Both options stay open until the user picks one, because accepting a lower score can be a valid trade-off only the user can weigh.
