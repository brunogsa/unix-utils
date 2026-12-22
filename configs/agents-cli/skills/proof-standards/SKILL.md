---
name: proof-standards
description: "USE PROACTIVELY when choosing, collecting, or reporting proof that a delivery works: spec and plan proof lists, verification runs, delivery reports, PR Evidences, NOT PROVEN or PENDING AFTER DEPLOY lines."
user-invocable: false
instructions-budget: 7
---

# Proof standards

Use the [catalog](references/catalog.md) to choose checks or report gaps. Record manual checks with the [template](assets/manual-proof-template.md).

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

Run the [collector](scripts/get-manual-evidence.py) with `python3 scripts/get-manual-evidence.py <checkout>` from this skill's directory. Return its JSON array of root-relative filenames.

The array lists `proof_*.md` files first, then legacy `evidence_*.md` and `manual-tests-evidences.md` files from earlier runs.

The [tests](scripts/tests/) show which files qualify. Select only evidence for this change.

When automating a manual check, follow the manual-verification checklist rule in `test-standards`.

## Agree on the proof

- [Instruction] Propose checks from the user's perspective with the closest catalog rows during specification. Do this during planning only if the spec lacks an agreed list.
  - [Why] Examples help the user judge what each check proves.

- [Instruction] Let the user revise and confirm the list before recording it in the spec or plan.
  - [Why] Reviewers need an agreed list to spot omissions.

AI!: I expected no mention of brainstorm-how and to-plan in this file

- [Instruction] Record the user's prod-check intent as yes or no during `brainstorm-how` or `to-plan`.
  - [Why] This decision determines whether Medium requires production verification.

AI!: Not sure this bullet below should live here

- [Instruction] Check every agreed item at every `rate-change-risk` tier, including Low.
  - [Why] Each agreed item still needs evidence at the depth its tier requires.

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

At 5/7, prefer captured data through the CLI, API or UI. LocalStack, local DynamoDB and PostgreSQL in Docker qualify.

At 6/7, require a real response from a sandbox, staging, user acceptance, preproduction or read-only production service. Count staging deployments before merge only where permitted. Only infrastructure can earn 6/7 with `terraform plan` against the real account.

## Before merge

AI!: It seems this file is overcomplicated. Unslop, brofy. Remove obvious and duplicated statements. Be careful with instructions that are optional, but arent worded like that.

- [Instruction] Run the service and infrastructure locally before merge. Use remote production-like environments or mocks for external systems.
  - [Why] Local runs expose integration failures before deployment.

- [Instruction] Cap checks at 5/7 when all external systems are mocked or emulated, including captured replays.
  - [Why] Simulated responses cannot confirm live behavior.

- [Instruction] When running locally with production environment variables, block or mock production writes and mock or emulate the remaining dependencies.
  - [Why] A branch under test could change live data.

AI!: A proof is not an ensurance a process/discipline (like TDD) was executed. That process belong to other skills. A commit is not a proof.

- [Instruction] Record [TDD](../test-driven-development/SKILL.md) RED and GREEN commits and the verifier's raw RED log. Outside the chain, record both commits, both test titles and the RED failure reason.
  - [Why] The record shows the test failed for the intended reason before the implementation passed it.

## Evidence data and quality

- [Instruction] Include complete redacted commands, payloads and outputs in evidence, verification and reproduction records even when they exceed prose limits.
  - [Why] Readers cannot reproduce a check from a truncated command or result.

- [Instruction] Keep raw evidence in the untracked `proofs/` folder for the worktree's lifetime.
  - [Why] Reviewers need to check evidence independently through merge and from the PR body after cleanup.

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

## When evidence falls short

- [Instruction] Attempt each agreed pre-merge check. If a repository capability is missing, file a task, try the next-best proof and record `NOT PROVEN`, in that order.
  - [Why] Recording the missing capability before accepting weaker evidence keeps the original requirement visible.

- [Instruction] File work repository gaps as `[Side][Recommended]` and fix them in separate PRs. Reserve `[Harness]` for unix-utils.
  - [Why] Missing verification tools need their own work outside the delivery.

- [Instruction] Record shortfalls as nonblocking Important findings in delivery records. Use `NOT PROVEN: <item> - actual <N>/7 or unassessed, required <M>/7 - <why>`.
  - [Why] Readers need to see how much of the agreed proof the check established.

AI!: I expected no mention about PRs here. The PR skills that should mention this one.

- [Instruction] Put the gap in the scenario's fenced block and both scores in [PR evidence](../pr-proof-section/SKILL.md).
  - [Why] Each audience needs to see the shortfall.

## Checks after merge

AI!: A proof standards does not depends on the risk tier. A good practice is a good practice for a proof, no matter the delivery risk tier. I am finding it weird seeing risk tier mentions here, it seems they should happen somewhere else

- [Instruction] Label checks possible only after merge `PENDING AFTER DEPLOY: <item> - required score <N>/7 - <who checks, when>`. Omit the score for unscored actions.
  - [Why] A check that cannot run yet has no failure to report.

- [Instruction] Add each pending check as an after-deploy leaf in the criterion's `Proofs` tree.
  - [Why] A pre-merge reviewer can then distinguish pending work from missing proof.

- [Instruction] Raise an Important finding if PR evidence omits an agreed post-deploy check, its owner or its timing. Accept the author's format in a colleague's PR.
  - [Why] Without an owner and a deadline, reviewers can miss a pending check.

- [Instruction] Under `Após o deploy` in PR evidence, list each pending item and each `NOT PROVEN` item requiring production verification once. Include the fields below.
  - [Why] A single list prevents duplicate assignments.

  - [Example] Item | required score or `-` for unscored actions | before or after deployment | owner | when to check

- [Instruction] Require 7/7 immediately after deployment only for High or for Medium with prod-check intent set to yes.
  - [Why] Only a production check can inform an immediate rollback decision.

AI!: Again, I expected no mention to implement skill here. Maybe implement should reference this one, not the opposite.

- [Instruction] List human-owned actions in the delivery report's Attention section. Never let `implement` run them.
  - [Why] Actions such as applying Terraform remain under human control.

- [Instruction] Resume AI-owned checks in `implement` when the user confirms deployment or `watch-pr` tracks deployment through its opt-in `gh run watch` mode.
  - [Why] An earlier check could exercise the previous release.

- [Instruction] If a deployment check fails, prepare a hotfix or revert and wait for the user's decision.
  - [Why] The user chooses how to restore service.

AI!: I guess those prose and tables on this files should probably be refactored to be a reference, if lazy loadable, or maybe even a different skill? Let's discuss this
