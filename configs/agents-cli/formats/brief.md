# Interview brief

The brief lets a writer work without the original conversation. Expand on the session notes wherever the reader would otherwise need that context.

## Shared content

- Quote the starting material supplied by the caller exactly, including the original request when supplied.
- Include every finding with its `file:line` evidence.
- Under the literal heading `## Decisions`, record each choice, its rationale and the alternatives the user rejected with their reasons.
- Include all open questions, even those deferred because another answer is missing.

Both variants use the [acceptance criteria format](tac.md).

## Problem brief

`brainstorm-why-brief.md` covers the problem, goal, beneficiaries, success metrics and constraints. Include observable failures, corner cases, criterion IDs and the outcomes each covers.

Record what the end user can observe to verify success. Keep deferred HOW questions separate from problem decisions. Any later review findings belong in their own section with evidence.

## Solution brief

`brainstorm-how-brief.md` covers architecture, options, trade-offs, risks, mitigations and failure modes. Include each design decision's context, consequences and unresolved issues.

Keep the spec's criterion IDs and coverage when available. Include the delivery criteria, risks and covered outcomes.

The verification handoff adds the end user's check, the confirmed proofs paired with their criteria and the user's production check decision.
