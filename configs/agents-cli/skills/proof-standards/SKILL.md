---
name: proof-standards
description: "USE PROACTIVELY when choosing, collecting, or reporting proof that a delivery works: spec and plan proof lists, verification runs, delivery reports, PR Evidences, NOT PROVEN or PENDING AFTER DEPLOY lines."
user-invocable: false
instructions-budget: 7
---

# Proof standards

- [Instruction] Read [delivery proof](references/delivery-proof.md) when choosing, running, reporting or reviewing delivery checks, recording TDD evidence, or checking a deployment.
  - [Why] These cases need the required score, rules for shortfalls, or the RED and GREEN record.

For manual checks in a checkout, use the [manual proof template](assets/manual-proof-template.md). The [catalog](references/catalog.md) shows examples and explains what falls short.

The [evidence collector](scripts/get-manual-evidence.py) lists manual evidence in a checkout. Its [tests](scripts/tests/) show which files qualify.

## What counts as evidence

Evidence is a record another person can inspect. A proof connects that record to a claim by showing the starting conditions, action, expected result and observed result.

Start with what a user can see or retrieve. If the user cannot observe the outcome, use records an on-call engineer can trace to the same operation.

For example, a receipt proves the service accepted an order. To prove delivery, show the delivered item or a matching delivery record.

| Source | What to capture | What falls short |
|---|---|---|
| API | A replayable, redacted `curl` request with method, URL, headers and body. Include the response status, headers and body. Read back any claimed change. | A 200 response alone cannot prove the update persisted. |
| Screen | Screenshots or a recording of the action and resulting state. Show the same item before and after a change. | A success banner alone cannot prove the item survived a reload. |
| Command | The command, inputs, output, errors and exit status. Include the generated file or its relevant contents. | Exit zero alone cannot prove the file contains the requested data. |
| Logs and traces | The environment, time window, query and matching events. Follow a request or job ID through the final outcome. | A log saying "job started" cannot prove the job finished. |
| Data and metrics | A read-only query and its results, or a graph with the metric, units, filters and time range. Compare with the baseline. | A traffic spike alone cannot identify which request caused it. |

Apply the redaction rules below before saving or sharing any of these records. The format alone never determines the score.

## Manual proof in a checkout

Record multi-step, environment-dependent or irreversible manual checks in `proof_<slug>.md` in the current working directory. Keep the file untracked through PR handoff even when a delivery report exists.

Use the template to append each dated check and its redacted evidence under its task. Leave existing artifacts for the human to clean up.

Run `python3 scripts/get-manual-evidence.py <checkout>` from this skill's directory. Return its JSON array of root-relative filenames.

The array lists `proof_*.md` files first, then legacy `evidence_*.md` and `manual-tests-evidences.md` files from earlier runs.

An empty list means the script found no local manual evidence. The caller selects the evidence that applies to the exact change under review.

When automating a manual check, follow the manual-verification checklist rule in `test-standards`.

## Required scores by category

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

## The proof scale

The score measures how directly the evidence checks the claim.

| Score | What we have |
|---|---|
| 1/7 | Someone says it works. |
| 2/7 | We can point to the code or documentation supporting the claim. |
| 3/7 | We can walk through exactly how the behavior occurs. |
| 4/7 | A test calls the implementation directly and checks the result. |
| 5/7 | We use the product as a caller would, with external dependencies simulated or controlled. |
| 6/7 | We exercise the behavior against real external systems outside production. |
| 7/7 | We verify the behavior in production after deployment. |

A caller can use the CLI, API or UI. At 5/7, prefer replaying captured data. At 6/7, require a response from the external system.

Count a deployment to staging before merge only where allowed.

LocalStack, local DynamoDB and PostgreSQL in Docker support 5/7. They cannot establish how an external service responds. LocalStack implements only part of AWS.

Examples at 6/7 include calling a sandbox, staging or read-only production service. A permitted preproduction, user acceptance or staging deployment can also qualify.

For infrastructure only, `terraform plan` against the real account can support 6/7.

## Evidence data and quality

- [Instruction] Keep raw evidence in the untracked `proofs/` folder for the worktree's lifetime.
  - [Why] Reviewers need to check evidence independently through merge and from the PR body after cleanup.

  - [Example] A reproduction includes the complete redacted command, payload and output, even when the report summarizes them.

  - [Example] A PR includes the full text up to 100 lines and 64 KB. For larger files, it includes the cited rows and the path in the working directory.

  - [Example] For an image or video, the PR includes the GitHub upload link and the path in the working directory.

- [Instruction] Before saving evidence to `proofs/` or sharing it in a PR, mask secrets, tokens, personal data, authorization headers and cookie headers.
  - [Why] A PR body and a shared folder outlive the session, so an unmasked secret leaks to every later reader.

  - [Example] Cleanup leaves proof intact. When a delivery report is due, re-check that its evidence links resolve. A dead link counts as `NOT PROVEN`.

- [Instruction] Name each entry `proofs/<slug>/<commit7>-<what>-<session8>.<ext>`. Use `<commit7>-dirty` when tracked files had uncommitted changes.
  - [Why] The filename identifies the tested commit or shows that the check included uncommitted changes.

  - [Example] In `a1b2c3d-dirty-api-call-1a2b3c4d.json`, `-dirty` matches `git describe --dirty`. Untracked files do not count.

  - [Example] Evidence stays `NOT PROVEN` until you rerun the check if tracked changes were uncommitted, HEAD lacks the recorded commit or later changes go beyond tests and docs.

  - [Example] A commit is test- or doc-only when every path matches a test glob (`**/tests/**`, `*.test.*`, `test-*.sh`) or a doc glob (repo-root `*.md`, `docs/**`, `README*`).

  - [Example] Skill, agent, reference, `AGENTS.md` and `CLAUDE.md` files count as code, since the harness loads them.

- [Instruction] For each check, gate, script or manual probe, show that it fails when you introduce the problem it should catch. Until then, mark the item `NOT PROVEN`.
  - [Why] A check that always passes cannot detect a regression.

- [Instruction] Before claiming a fix or comparing results, reproduce the original behavior twice for intermittent symptoms and once otherwise. Identify missing evidence in a `NOT PROVEN` line.
  - [Why] Without the original symptom, you have no way to compare behavior before and after the fix.

  - [Example] The claim stays `NOT PROVEN` if you omit the state before or after the change or use a different path than agreed.

- [Instruction] Check each proof against all six questions below.
  - [Why] A missing check can hide a failure, an unexpected write or interference with another session.

| Check | What a reviewer verifies |
|---|---|
| User path | Did the check use the interface a user actually calls and show what a person would inspect by hand, without internal setters or test-only endpoints? |
| Action and result | Does the record show both the action and the resulting state? A final screen alone omits the action. |
| Side effects | Did the check cover visible results and side effects such as files, database rows or messages? |
| Dry runs | For a dry run or test mode, did the observer verify which file, network and Git operations it skipped? |
| Measurements | For latency, counts or coverage, how many runs support the result, how much did the values vary and what limits a twofold improvement? |
| Cleanup | Did the local run stop only processes it started, without killing processes by name? |
