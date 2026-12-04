# TAC proof finding

Use this shape when a review of another person's PR finds a gap in the proof of a Testable Acceptance Criterion (TAC), a `### AC-N` heading in the spec or plan. The PR author owns the proof choice, so the finding states the gap and the user decides whether to raise it.

```markdown
### N. 🟡 [Recommended] Proof below ideal - <TAC title>

- **TAC:** > <the TAC text, quoted in full>

- **Proof now:** step <N> of the evidence-standards proof scale - <what gives it, as `path:line` or the artifact link>

- **Ideal proof:** step <M> - <why that step, quoting the plan's `## Verification per TAC` row when a plan exists, else the evidence-standards rule that sets it>

- **Your call:** keep as is (accept step <N>; record `NOT PROVEN: <item> - reached step <N>, needs step <M> - <why>`) or raise the proof (ask the author for <the concrete step-<M> proof>)
```

- Quote the TAC rather than naming it by its `AC-N` id, because the reader of a posted comment may not have the spec open.

- Cite the scale step from the [evidence-standards](../../evidence-standards/SKILL.md) proof scale, so both levels read on the same 7-step scale.

- Write `Proof now: step 1 - no proof found` when the PR shows none, rather than dropping the line.

- Never phrase the finding as a demand. Both options stay open until the user picks one, because accepting a lower step can be a valid trade-off only the user can weigh.
