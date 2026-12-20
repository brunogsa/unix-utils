# TAC proof finding

Use this shape when a review of another person's PR finds a gap in the proof of a Testable Acceptance Criterion (TAC), a `### UTAC-<n>` heading in the spec or plan, or a `### DTAC-<n>` heading in the plan. The PR author owns the proof choice, so the finding states the gap and the user decides whether to raise it.

```markdown
### N. 🟡 [Recommended] Proof below plan - <TAC title>

- **TAC:** > <the TAC text, quoted in full>

- **Actual Evidence Score:** <N>/7 or unassessed - <proof-review's evidence, SHA and artifact link, or reason unavailable>

- **Planned Evidence Score:** <M>/7 - <quoted plan method, when available>

- **Required Score:** <R>/7 - <category and requirement from proof-review>

- **Your call:** keep the available evidence or ask the author for <the concrete missing observation>.
```

- Quote the TAC rather than naming it by its `UTAC-<n>` or `DTAC-<n>` id, because the reader of a posted comment may not have the spec open.

- Cite the scale step from the [proof-standards](../../proof-standards/SKILL.md) proof scale, so both levels read on the same 7-step scale.

- Copy the actual score and its evidence from proof-review. Use `unassessed` when proof-review cannot establish it. Below-required or unassessed required items are Important `NOT PROVEN` findings, regardless of whether the author chooses to add proof. Keep agreed `PENDING AFTER DEPLOY` items distinct. Explain shortfalls against the plan even when the requirement is met.

- Never phrase the finding as a demand. Both options stay open until the user picks one, because accepting a lower step can be a valid trade-off only the user can weigh.
