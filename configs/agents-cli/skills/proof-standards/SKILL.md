---
name: proof-standards
description: "Use when choosing, collecting or reviewing evidence for a claim. Defines the seven proof levels, category minimums and how to tell whether a result still applies."
user-invocable: false
instructions-budget: 7
---

# Proof standards

Use the [catalog](references/catalog.md) to choose a check or see what to capture. For manual checks in a checkout, follow [recording and finding manual evidence](references/manual-evidence.md).

## What counts as evidence

Evidence is a record someone else can inspect. Proof connects that record to a claim. Show the starting conditions, action, expected result and observed result.

A commit identifies the revision. It cannot show what happened when the code ran.

Start with what a user can see or retrieve. If the user cannot observe the outcome, use records an on-call engineer can trace to the same operation.

For example, a receipt proves the service accepted an order. To prove delivery, show the delivered item or a matching delivery record.

AI!: I expected no mention of brainstorm-how and to-plan in this file

AI!: Not sure this bullet below should live here

## The proof scale

The score measures how directly the evidence checks the claim.

| Score | What we have |
|---|---|
| 1/7 | Someone says it works. |
| 2/7 | We can point to the code or documentation supporting the claim. |
| 3/7 | We can walk through exactly how the behavior occurs. |
| 4/7 | A test calls the implementation directly and checks the result. |
| 5/7 | We use the product as a caller would, with external dependencies simulated or controlled. |
| 6/7 | A real external system responds to the check, for example in staging or through a read-only production query. |
| 7/7 | We verify the behavior in production after deployment. |

At 5/7, prefer captured data through the CLI, API or UI. LocalStack, local DynamoDB and PostgreSQL in Docker can support this score.

- [Instruction] Cap checks at 5/7 when all external systems are mocked or emulated, including captured replays.
  - [Why] Simulated responses cannot confirm live behavior.

- [Instruction] When running locally with production environment variables, block or mock production writes and mock or emulate all remaining dependencies.
  - [Why] A branch under test could change live data.

At 6/7, the response can come from a sandbox, staging, user acceptance, preproduction or a read-only production service. Count pre-merge staging deployments only where permitted.

For infrastructure only, `terraform plan` against the real account can support 6/7.

## Required scores by category

AI!: I think we should present the score scale first, then the required score per category

Use these minimums before merge. The plan checker reads each category and score here.

| Delivery type | Required score |
|---|---|
| Backend & integrations | 6 |
| Frontend & design | 5 |
| Bug fix | 5 |
| Infra | 6 |
| Observability | 6 |
| Harness, skills & docs | 2 |
| Design docs (ADR/RFC/HLD/LLD) | 2 |
| Learning new software | 2 |
| Data exploration | 6 |
| Refactor | 4 |
| CI tooling | 4 |
| Chore script | 4 |

AI!: It seems this file is overcomplicated. Unslop, brofy. Remove obvious and duplicated statements. Be careful with instructions that are optional, but arent worded like that.

AI!: A proof is not an ensurance a process/discipline (like TDD) was executed. That process belong to other skills. A commit is not a proof.

## Evidence quality

- [Instruction] Include complete redacted commands, payloads and outputs in evidence, verification and reproduction records even when they exceed prose limits.
  - [Why] Readers cannot reproduce a check from a truncated command or result.

- [Instruction] Before saving evidence or sharing it, mask secrets, tokens, personal data, authorization headers and cookie headers.
  - [Why] Anyone who can read the saved record could reuse exposed credentials.

- [Instruction] Treat missing or broken evidence links as `NOT PROVEN` until you can inspect the record.
  - [Why] A link alone cannot establish the result.

- [Instruction] Rerun checks if tracked files were dirty, the tested commit is absent from HEAD or later commits changed more than tests and documentation. Until then, mark the result `NOT PROVEN`.
  - [Why] An earlier run may describe different behavior.

Untracked files do not make a run dirty. The only qualifying test and documentation paths are `**/tests/**`, `*.test.*`, `test-*.sh`, root-level `*.md`, `docs/**` and `README*`. Every changed path must qualify.

Skills, agents, references, `AGENTS.md` and `CLAUDE.md` count as code because they affect execution.

- [Instruction] When claiming that a check, gate, script or manual probe detects a problem, demonstrate a failure with that problem present. Otherwise mark detection `NOT PROVEN`.
  - [Why] A check that always passes cannot detect a regression.

- [Instruction] Before claiming a fix or comparing results, reproduce the original behavior twice for intermittent symptoms and once otherwise. Mark missing evidence `NOT PROVEN`.
  - [Why] Without the original symptom, you have no way to compare behavior before and after the fix.

  - [Example] The claim stays `NOT PROVEN` if you omit the state before or after the change or use a different path than agreed.

- [Instruction] Check the user path, action, result and side effects. Apply the remaining questions when the proof involves a dry run, measurements or local processes.
  - [Why] A missing check can hide a failure, an unexpected write or interference with another session.

| Check | What a reviewer verifies |
|---|---|
| User path | Did the check use the interface a user actually calls and show what a person would inspect by hand, without internal setters or test-only endpoints? |
| Action and result | Does the record show both the action and the resulting state? A final screen alone omits the action. |
| Side effects | Did the check cover visible results and side effects such as files, database rows or messages? |
| Dry runs | For a dry run or test mode, did the observer verify which file, network and Git operations it skipped? |
| Measurements | For latency, counts or coverage, how many runs support the result, how much did the values vary and what limits a twofold improvement? |
| Cleanup | Did the local run stop only processes it started, without killing processes by name? |

AI!: I expected no mention about PRs here. The PR skills that should mention this one.

AI!: A proof standards does not depends on the risk tier. A good practice is a good practice for a proof, no matter the delivery risk tier. I am finding it weird seeing risk tier mentions here, it seems they should happen somewhere else

AI!: Again, I expected no mention to implement skill here. Maybe implement should reference this one, not the opposite.

AI!: I guess those prose and tables on this files should probably be refactored to be a reference, if lazy loadable, or maybe even a different skill? Let's discuss this
