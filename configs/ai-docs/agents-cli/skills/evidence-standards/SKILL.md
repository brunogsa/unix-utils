---
name: evidence-standards
description: "USE PROACTIVELY when choosing, collecting, or reporting proof that a delivery works: spec and plan proof lists, verification runs, delivery reports, PR Evidences, NOT PROVEN or PENDING AFTER DEPLOY lines."
user-invocable: false
instructions-budget: 15
---

# Evidence Standards

## Manual proof in a checkout

Write multi-step, environment-dependent or irreversible manual checks to `evidence_<slug>.md` in CWD. Keep the file untracked for review through PR handoff. Use the [manual proof template](assets/manual-proof-template.md) to append each dated check and its redacted evidence under its task. Keep existing artifacts available for the human's cleanup.

For manual proof discovery, run `python3 scripts/get-manual-evidence.py <checkout>` from this skill's directory. Return its JSON array of root-relative filenames. It includes current evidence files and `manual-tests-evidences.md` from earlier runs. An empty list means no local manual evidence was found. The caller selects evidence relevant to its pinned change.

Principles for what counts as proof that a delivery works. Open [`references/catalog.md`](references/catalog.md) when you propose, check, or report proof for a delivery type.

## The proof scale

Every proof item reaches one step of this 7-step scale, lowest first.

| Step | Proof |
|---|---|
| 1 | You said so. |
| 2 | You pointed at the line: a `file:line`, or the library's source. |
| 3 | You walked the failure step by step. |
| 4 | Whitebox test: a unit or integration test calling the real code. |
| 5 | Blackbox test: the entrypoint or service run end to end, with externals mocked or emulated, preferably replaying captured prod or prod-like data. |
| 6 | Real non-prod run: a real external system answers. A pre-prod/UAT/stage deploy counts before merge only where the repo allows it; a QA sandbox counts only when it is a real environment, not an emulator. |
| 7 | Verified in prod after deploy. |

- [Example] Step 5 emulators: LocalStack, a local DynamoDB and a Docker Postgres.
  - [Why] Each answers what its authors implemented, not what the real system does, and LocalStack covers only part of AWS.

- [Example] Step 6: the local service pointed at a sandbox, stage or read-only prod; a pre-prod/UAT/stage deploy; `terraform plan` against the real account, for Infra only.

## Proof before merge

- [Instruction] Run the before-merge real run as the local service plus local infra, with external systems pointed at prod-like environments or mocked.
  - [Why] A run with every external mocked or emulated reaches step 5 only, since a mock answers what its author wrote.

  - [Example] Prod-like means a non-local environment only: a QA sandbox, or prod read-only. A mock replaying captured real responses still counts as mocked.

- [Instruction] Record each agreed proof shortfall as a nonblocking Important finding using `NOT PROVEN: <item> - reached step <N>, needs step <M> - <why>` in delivery records.
  - [Why] Without the step, `NOT PROVEN` says only that proof is missing, not how far it got.

  - [Example] `NOT PROVEN: Protheus readback - reached step 4, needs step 6 - no Protheus sandbox reachable`.

  - [Example] The delivery report carries the legacy line in the scenario fence. [PR evidence](../format-pr-evidence/SKILL.md) shows the reached and required levels.

- [Instruction] In delivery records, label a check that only runs after merge `PENDING AFTER DEPLOY: <item> - step <N> - <who checks, when>`.
  - [Why] A check not yet runnable is not a failed proof, so it raises no finding.

  - [Example] [PR evidence](../format-pr-evidence/SKILL.md) shows the required level, the owner, and when the check runs.

  - [Example] An after-deploy action with no proof step, such as a terraform apply, reads `PENDING AFTER DEPLOY: <action> - <who, when>`.

  - [Example] Step 6 pending applies in a repo that applies to stage only after merge, such as an Observability alarm.

  - [Example] Infra in that repo still reaches step 6 before merge through the real-account `terraform plan`; only its post-apply read is pending.

- [Instruction] Raise an Important finding when the PR evidence omits an agreed post-deploy check, its owner, or its timing.
  - [Why] A check without an owner and timing can be missed after deployment.

  - [Example] A colleague's PR can show QA evidence in the author's format. Pending checks list owner and timing in that format, with or without the `PENDING AFTER DEPLOY` marker.

- [Instruction] Record the proof of a test written under the [TDD chain](../test-driven-development/SKILL.md) as the verifier's RED commit with its RED log, plus the GREEN commit.
  - [Why] The RED commit and its raw log show the test failed for the intended reason before the code existed.

  - [Example] TDD done outside the chain keeps `(commit1, red test title + failure reason)` plus `(commit2, green test title)`.

Turning a manual check into an automated test follows the manual-verification checklist rule in `test-standards`.

## Tier, choice and the unavailable chain

- [Instruction] Check the agreed proof list on every `rate-change-risk` tier, Low included, and require step 7 only on High, or on Medium whose recorded prod-check intent is yes.
  - [Why] Tier scales depth, but the agreed list holds on every tier, and the tier is unknown when the intent is decided.

  - [Example] The human's proof decision in brainstorm-how or to-plan records a prod-check intent, yes or no, for every delivery.

  - [Example] Low is never asked for step 7; a Low step-6 stage check that runs only after merge reads `PENDING AFTER DEPLOY` with an after-deploy leaf in its criterion's `**Proofs**` tree.

  - [Example] A Low item with no after-merge proof falls back to the next-best pre-merge proof and stays `NOT PROVEN`.

- [Instruction] Propose the delivery's proof items with the closest catalog rows cited, let the user adjust and confirm them, and record the agreed list in the spec or plan.
  - [Why] Proof is chosen per delivery, which makes the later check mechanical: each agreed item is delivered or marked.

  - [Example] The AI proposes in the spec stages from the final user's view, and in the plan stages only when the spec records no agreed list.

- [Instruction] Apply the proof-unavailable chain to every agreed before-merge item in this order: prove before merge, file the repo's missing ability, fall back to the next-best proof, write `NOT PROVEN`.
  - [Why] Each later step is reached only after the earlier one failed, so a gap is filed before it is accepted.

  - [Example] Infra gets its step 6 from a pre-prod/UAT/stage environment or the real account (`terraform plan`); Observability only from the alarm reproduced in a pre-prod/UAT/stage environment.

  - [Example] A prod-behavior check can run on the user's own branch with the local app's env vars set to prod's, prod writes mocked or blocked, and the rest mocked or emulated.

  - [Example] A missing ability is a `[Side][Recommended]` task in a work repo, fixed in a PR apart from the delivery's.

  - [Example] Missing abilities: no real non-prod environment, and no local run with prod env vars.

  - [Example] Only a gap in the user's own harness (unix-utils) becomes a `[Harness]` item.

- [Instruction] On a High delivery, or a Medium one with prod-check intent yes, run a verification just after the deploy.
  - [Why] Step 7 is the only proof of prod behavior, and the decision it feeds cannot wait for a later report.

  - [Example] An after-deploy "(step 7 of 7)" leaf in a plan criterion's `**Proofs**` tree appears once under `Após o deploy` in the PR evidence.

  - [Example] Each row reads: item | required step, or `-` for a stepless action | before or after deploy | who checks | when.

  - [Example] A row a human checks, such as a terraform apply, is listed in the delivery report's Attention list as a reminder, and implement never runs it.

  - [Example] Every `PENDING AFTER DEPLOY` line maps to one such row, whatever the tier, and so does a `NOT PROVEN` item that needs a post-deploy check on High or Medium-with-intent-yes.

  - [Example] implement's after-deploy resume mode runs the rows the AI checks, started by the user's "merged/deployed" message or by watch-pr's opt-in deploy flag following the deploy workflow with `gh run watch`.

  - [Example] A failed check becomes a failed proof; the AI prepares a quick hotfix or a revert and waits for the user's decision.

## Evidence data and quality

- [Instruction] Keep raw evidence data in the untracked CWD folder `evidences/` for the worktree's lifetime, never in /tmp or the scratchpad.
  - [Why] A reviewer sees only the PR body, so proof must survive until the PR merges and stay checkable after cleanup.

  - [Example] It holds request cURLs, `.json` payloads, `.csv` files, videos, images, and the TDD chain's RED logs.

  - [Example] A text file at or under 100 lines and 64 KB is pasted whole into the PR; a larger one gets the rows each claim cites plus its CWD path.

  - [Example] An image or video gets a GitHub upload link plus its CWD path.

- [Instruction] Mask tokens, `Authorization:` and cookie headers, secrets and PII before writing them to `evidences/` or pasting them into a PR.
  - [Why] A PR body and a shared folder outlive the session, so an unmasked secret leaks to every later reader.

  - [Example] Cleanup leaves proof intact. When a delivery report is due, re-check that its evidence links resolve. A dead link counts as `NOT PROVEN`.

- [Instruction] Name each entry `evidences/<slug>/<commit7>-<what>-<session8>.<ext>`, writing the commit part as `<commit7>-dirty` when tracked files had uncommitted changes.
  - [Why] The name alone tells a checker which commit the proof ran against, or that it ran on code no commit holds.

  - [Example] `a1b2c3d-dirty-api-call-1a2b3c4d.json`; the `-dirty` suffix is the one `git describe --dirty` appends, and untracked files do not count.

  - [Example] Stale, so `NOT PROVEN` until re-run: a non-test, non-doc path changed since the stamped commit; captured dirty; or the stamped commit is not an ancestor of HEAD.

  - [Example] A commit is test- or doc-only when every path matches a test glob (`**/tests/**`, `*.test.*`, `test-*.sh`) or a doc glob (repo-root `*.md`, `docs/**`, `README*`).

  - [Example] Skill, agent, reference, `AGENTS.md` and `CLAUDE.md` files count as code, since the harness loads them.

- [Instruction] Show a check, gate, script or manual probe failing on a broken variant of what it guards before offering it as proof; until then its item is `NOT PROVEN`.
  - [Why] A check never seen failing proves nothing, since it may pass whatever the code does.

- [Instruction] Reproduce the before-state, twice where the symptom is intermittent, before any before/after or bug-fix claim, and name the missing half in a `NOT PROVEN` line.
  - [Why] Without a reproduced symptom there is no baseline, so a fix claim has nothing to compare against.

  - [Example] The missing half is the before-state, the after-state, or the agreed path; proof through a different path than the agreed one is `NOT PROVEN`, not a pass.

- [Instruction] Meet the six proof-quality standards in every proof, taken from the Evidence and Cleanup sections of `pstack/skills/create-verification-skill/SKILL.md`.
  - [Why] A proof that skips one can look green while the user's path, a write, or another session's process was never checked.

  - [Example] (a) Exercise the real user path, never internal setters or test-only endpoints.

  - [Example] (b) Capture the action and the resulting state, not just the final screen.

  - [Example] (c) Check side effects - files written, rows inserted, messages sent - alongside what is visible.

  - [Example] (d) Count a dry-run or test mode only after observing what it really skips: files, network, git refs.

  - [Example] (e) A numeric proof - latency, counts, coverage - carries its run count, its spread and the limiter, and answers "why not double?".

  - [Example] (f) A local run kills only the processes it started, never by process name.
