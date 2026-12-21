---
name: proof-standards
description: "USE PROACTIVELY when choosing, collecting, or reporting proof that a delivery works: spec and plan proof lists, verification runs, delivery reports, PR Evidences, NOT PROVEN or PENDING AFTER DEPLOY lines."
user-invocable: false
instructions-budget: 7
---

# Evidence Standards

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

## Evidence in acceptance criteria

AI!: This section should be in the file that defines the TAC format, not here.

Start Testable Acceptance Criteria with the collapsed scale from the template. For each proof, name the artifact and the specific result a reader should see.

Use two short sentences at most. Apply [bro](../bro/SKILL.md) and [unslop](../unslop/SKILL.md) to each item.

- Logs showing the slow command stopped after two seconds and left no child processes.
  - **Planned Evidence Score** - 5/7. Run the CLI against a controlled project.
  - **Required Score for category 'CI tooling'** - 4/7.

Use the category minimum above. Explain the planned method after its score. If that method falls short, flag the gap before approval. Keep the agreed scores intact during implementation.

For prose, start with `Review check` and keep the task tag, named questions and `**Answer**` slot after the scores.

For production, start with `After deploy:`, name the owner and timing, and plan for 7/7.

Only [proof-review](../proof-review/SKILL.md) assigns the Actual Evidence Score from checked artifacts. Keep it in the review record. Missing or stale evidence stays unassessed.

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

- [Instruction] Meet the six proof-quality standards in every proof, taken from the Evidence and Cleanup sections of `pstack/skills/create-verification-skill/SKILL.md`.
  - [Why] Skipping one can hide an untested user path, an unchecked write or interference with another session's process.

  - [Example] (a) Exercise the real user path, never internal setters or test-only endpoints.

  - [Example] (b) Capture both the action and the resulting state. The final screen alone omits the action.

  - [Example] (c) Check visible results and side effects such as files written, rows inserted and messages sent.

  - [Example] (d) Count a dry-run or test mode only after observing what it really skips: files, network, git refs.

  - [Example] (e) For latency, counts or coverage, report the run count, spread and limiting factor. Answer "why not double?".

  - [Example] (f) A local run kills only the processes it started, never by process name.

AI!: I am missing definitions here of what I consider proper evidences/proofs, cURLs (request + response), logs, screenshots and basically everything a user would see to check if something works, or as a fallback, what an oncall engineer would see to verify something
