# Interview brief

Every interview has a brief that lets a reader recover its context without the original conversation. Keep each concise entry in the [note format](note.md), including research and round summaries. Verbatim human messages are exempt.

## Template

```markdown
# Interview brief for <topic>

## Resume here

### Goal and scope

<Goal and scope>

### Next step

<Next step, if needed>

## Decisions

- <Current decision, rationale and round link>

## Open questions

- <Unresolved question>

## Research

### <Topic>

- <Finding and source link>

## Rounds

### Round 1

#### What prompted this

<Short prompt summary>

#### User's message

<Verbatim message in a fence>

#### My interpretation

<Short interpretation>
```

## Shared content

- Keep the goal and scope current. Include the next step when it helps the reader resume. Derive progress from decisions and open questions.

- Give each current decision, its reason and the reasons for rejecting alternatives. Link to the relevant rounds, including the choice it supersedes.

- Include all open questions, including questions that arise during the interview and those deferred because another answer is missing.

- Group research by topic. Separate facts from inferences. Link to public sources and commit-pinned code lines. For unpublished findings, give `file:line` evidence locally.

- Repeat the three round subheadings for each message, including the original request and supplied material. Use a fence longer than any matching fence in the message.

For problem and solution interviews, use the [acceptance criteria format](tac.md) for the following details.

## Problem brief

The problem brief covers the problem, goal, beneficiaries, success metrics and constraints. Include observable failures, corner cases, criterion IDs and the outcomes each covers.

Record what the end user can observe to verify success. Keep deferred HOW questions separate from problem decisions. Any later review findings belong in their own section with evidence.

## Solution brief

The solution brief covers architecture, options, trade-offs, risks, mitigations and failure modes. Include each design decision's context, consequences and unresolved issues.

Keep the spec's criterion IDs and coverage when available. Include the delivery criteria, risks and covered outcomes.

The verification handoff adds the end user's check, the confirmed proofs paired with their criteria and the user's production check decision.
