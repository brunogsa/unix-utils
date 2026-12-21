---
name: proof-standards
description: "USE PROACTIVELY when choosing, collecting, or reporting proof that a delivery works: spec and plan proof lists, verification runs, delivery reports, PR Evidences, NOT PROVEN or PENDING AFTER DEPLOY lines."
user-invocable: false
instructions-budget: 7
---

# Proof standards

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

Apply the redaction rules below before saving or sharing any of these records. An artifact's format alone never determines its score.

## Manual proof in a checkout

Record multi-step, environment-dependent or irreversible manual checks in `proof_<slug>.md` in the current working directory. Keep the file untracked through PR handoff even when a delivery report exists.

Use the [manual proof template](assets/manual-proof-template.md) to append each dated check and its redacted evidence under its task. Leave existing artifacts for the human to clean up.

Run `python3 scripts/get-manual-evidence.py <checkout>` from this skill's directory. Return its JSON array of root-relative filenames.

The array lists `proof_*.md` files first, then legacy `evidence_*.md` and `manual-tests-evidences.md` files from earlier runs.

An empty list means the script found no local manual evidence. The caller selects evidence relevant to its pinned change.

When automating a manual check, follow the manual-verification checklist rule in `test-standards`.

## Required scores by category

Use these minimums before merge. The plan checker reads each category and score here. The [catalog](references/catalog.md) gives examples and explains what falls short.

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

The score measures how directly the evidence checks the claim. It says nothing about how much work remains.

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

Count a stage deployment before merge only where allowed.

- [Example] Emulators at 5/7 include LocalStack, a local DynamoDB and a Docker Postgres.
  - [Why] Each answers what its authors implemented, not what the real system does, and LocalStack covers only part of AWS.

- [Example] At 6/7, examples include the local service pointed at a sandbox, stage or read-only prod; a pre-prod/UAT/stage deploy; `terraform plan` against the real account, for Infra only.

- [Instruction] Read [delivery proof](references/delivery-proof.md) when choosing, running, reporting or reviewing delivery checks, recording TDD evidence, or checking a deployment.
  - [Why] These cases need the required score, rules for shortfalls, or the RED and GREEN record.

AI!: This section should be in the file that defines the TAC format, not here.

## Evidence data and quality

- [Instruction] Keep raw evidence in the untracked `proofs/` folder for the worktree's lifetime.
  - [Why] Reviewers need to check evidence independently through merge and from the PR body after cleanup.

  - [Example] A reproduction includes the complete redacted command, payload and output, even when the report summarizes them.

  - [Example] A text file at or under 100 lines and 64 KB is pasted whole into the PR; a larger one gets the rows each claim cites plus its CWD path.

  - [Example] An image or video gets a GitHub upload link plus its CWD path.

- [Instruction] Before saving evidence to `proofs/` or sharing it in a PR, mask secrets, tokens, personal data, authorization headers and cookie headers.
  - [Why] A PR body and a shared folder outlive the session, so an unmasked secret leaks to every later reader.

  - [Example] Cleanup leaves proof intact. When a delivery report is due, re-check that its evidence links resolve. A dead link counts as `NOT PROVEN`.

- [Instruction] Name each entry `proofs/<slug>/<commit7>-<what>-<session8>.<ext>`. Use `<commit7>-dirty` when tracked files had uncommitted changes.
  - [Why] The filename identifies the tested commit or shows that the check included uncommitted changes.

  - [Example] `a1b2c3d-dirty-api-call-1a2b3c4d.json`; the `-dirty` suffix is the one `git describe --dirty` appends, and untracked files do not count.

  - [Example] Stale, so `NOT PROVEN` until re-run: a non-test, non-doc path changed since the stamped commit; captured dirty; or the stamped commit is not an ancestor of HEAD.

  - [Example] A commit is test- or doc-only when every path matches a test glob (`**/tests/**`, `*.test.*`, `test-*.sh`) or a doc glob (repo-root `*.md`, `docs/**`, `README*`).

  - [Example] Skill, agent, reference, `AGENTS.md` and `CLAUDE.md` files count as code, since the harness loads them.

- [Instruction] Show that a check, gate, script or manual probe fails on a broken variant of what it guards. Until then, mark the item `NOT PROVEN`.
  - [Why] A check that always passes cannot detect a regression.

- [Instruction] Before claiming a fix or comparing results, reproduce the original behavior twice for intermittent symptoms and once otherwise. Identify missing evidence in a `NOT PROVEN` line.
  - [Why] Without a reproduced symptom there is no baseline, so a fix claim has nothing to compare against.

  - [Example] The missing half is the before-state, the after-state, or the agreed path; proof through a different path than the agreed one is `NOT PROVEN`, not a pass.

AI!: The bullet below mentions an external skill. Not sure that should be necessary here or not

- [Instruction] Check each proof against all six questions below.
  - [Why] A missing check can hide a failure, an unexpected write or interference with another session.

| Check | What a reviewer verifies |
|---|---|
| User path | Did the check use the actual interface a user calls, without internal setters or test-only endpoints? |
| Action and result | Does the record show both the action and the resulting state? A final screen alone omits the action. |
| Side effects | Did the check cover visible results and side effects such as files, database rows or messages? |
| Dry runs | For a dry run or test mode, did the observer verify which file, network and Git operations it skipped? |
| Measurements | For latency, counts or coverage, how many runs support the result, how far apart were they and what limits a twofold improvement? |
| Cleanup | Did the local run stop only processes it started, without killing processes by name? |

AI!: I am missing definitions here of what I consider proper evidences/proofs, cURLs (request + response), logs, screenshots and basically everything a user would see to check if something works, or as a fallback, what an oncall engineer would see to verify something
