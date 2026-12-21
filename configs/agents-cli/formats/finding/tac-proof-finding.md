# TAC proof finding

Use this format when reviewing another person's PR reveals a gap in the proof of a Testable Acceptance Criterion (TAC).

Look for a `#### UTAC-<n>` heading in the spec or plan, or a `#### DTAC-<n>` heading in the plan.

The PR author chooses the proof. State the gap and let the user decide whether to raise it.

```markdown
### N. 🔴 [Important] NOT PROVEN - <TAC title>

- **TAC:** > <the TAC text, quoted in full>

- **Actual Evidence Score:** <N>/7 or unassessed - <proof-review's evidence, SHA and artifact link, or reason unavailable>

- **Planned Evidence Score:** <M>/7 - <quoted plan method, when available>

- **Required Score:** <R>/7 - <category and requirement from proof-review>

- **Your call:** keep the available evidence or ask the author for <the concrete missing observation>.
```

- Quote the TAC itself. A reader without the spec cannot look up a `UTAC-<n>` or `DTAC-<n>` ID.

- Cite the [proof-standards](../../skills/proof-standards/SKILL.md#the-proof-scale) scale for each score. Omit the Planned Evidence Score line when no plan is available.

- Copy the actual score and its evidence from proof-review. Use `unassessed` when proof-review cannot establish it.
  - Use the Important `NOT PROVEN` heading when the actual score falls below the requirement or remains unassessed. This applies even if the author decides against adding proof.

  - Use `### N. 🟡 [Recommended] Proof below plan - <TAC title>` when the actual score meets the requirement but falls short of the plan.
    - List agreed `PENDING AFTER DEPLOY` items separately. Name who will check each one and when.

- Never phrase the finding as a demand. Keep both options open until the user decides whether accepting a lower score is worth the trade-off.
