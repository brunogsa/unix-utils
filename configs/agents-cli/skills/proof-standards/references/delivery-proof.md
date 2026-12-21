# Delivery proof

## Proof before merge

- [Instruction] Include complete redacted commands, payloads and outputs in evidence, verification and reproduction artifacts even when they exceed prose limits.
  - [Why] A reader cannot reproduce a check from a truncated command or result.

- [Instruction] Before merge, run the service and infrastructure locally. Use production-like environments or mocks for external systems.
  - [Why] Mocking or emulating every external system caps the score at 5/7 because the responses reflect the mock's design.

  - [Example] A production-like environment must be remote, such as a QA sandbox or read-only production. A mock replaying captured real responses still counts as mocked.

- [Instruction] If evidence falls short of the agreed proof, record a nonblocking Important finding in delivery records using `NOT PROVEN: <item> - actual <N>/7 or unassessed, required <M>/7 - <why>`.
  - [Why] The score on a `NOT PROVEN` item tells readers how much of the agreed proof the check established.

  - [Example] `NOT PROVEN: Protheus readback - actual 4/7, required 6/7 - no Protheus sandbox reachable`.

  - [Example] The delivery report shows the gap in the scenario’s fenced block. [PR evidence](../../pr-proof-section/SKILL.md) shows the actual and required scores.

- [Instruction] In delivery records, label a check that only runs after merge `PENDING AFTER DEPLOY: <item> - required score <N>/7 - <who checks, when>`.
  - [Why] A check that cannot run yet has no failure to report.

  - [Example] [PR evidence](../../pr-proof-section/SKILL.md) shows the required score, the owner, and when the check runs.

  - [Example] An after-deploy action with no proof score, such as a terraform apply, reads `PENDING AFTER DEPLOY: <action> - <who, when>`.

  - [Example] A 6/7 Observability alarm check remains pending when the repo deploys to stage only after merge.

  - [Example] In that repo, `terraform plan` against the real account still earns 6/7 for Infra before merge. Only the check that reads the resource after applying the change remains pending.

- [Instruction] Raise an Important finding when the PR evidence omits an agreed post-deploy check, its owner, or its timing.
  - [Why] A check without an owner and timing can be missed after deployment.

  - [Example] A colleague's PR can show QA evidence in the author's format. Pending checks list owner and timing in that format, with or without the `PENDING AFTER DEPLOY` marker.

- [Instruction] For a test written under the [TDD chain](../../test-driven-development/SKILL.md), record the verifier's RED commit and RED log plus the GREEN commit.
  - [Why] The RED commit and its raw log show the test failed for the intended reason before the code existed.

  - [Example] TDD done outside the chain keeps `(commit1, red test title + failure reason)` plus `(commit2, green test title)`.

## Tier, choice and the unavailable chain

- [Instruction] Check every agreed proof on all `rate-change-risk` tiers, including Low. Require 7/7 only for High or for Medium with recorded prod-check intent set to yes.
  - [Why] The user chooses proof before knowing the risk tier. The tier changes the depth required for the same list.

  - [Example] In brainstorm-how or to-plan, the human decides whether to check production for each delivery. Record that decision as prod-check intent, yes or no.

  - [Example] Low never requires 7/7.

  - [Example] For a Low 6/7 staging check that runs only after merge, use `PENDING AFTER DEPLOY` and an after-deploy leaf in the criterion’s `Proofs` tree.

  - [Example] A Low item with no after-merge proof falls back to the next-best pre-merge proof and stays `NOT PROVEN`.

- [Instruction] Propose proof items and cite the closest catalog rows. Let the user adjust and confirm the list, then record it in the spec or plan.
  - [Why] An agreed list lets reviewers check whether each item has evidence or a recorded gap.

  - [Example] The AI proposes proof from the end user's perspective during the spec stages. It proposes proof during planning only if the spec lacks an agreed list.

- [Instruction] Follow the proof-unavailable chain in order. Attempt each agreed pre-merge check, file a task for the missing repository capability, try the next-best proof and record `NOT PROVEN`.
  - [Why] Each step follows a failed attempt at the previous one, so the record identifies the gap before accepting it.

  - [Example] Infra earns 6/7 in preproduction, UAT, staging or the real account (`terraform plan`). Observability requires reproducing the alarm in preproduction, UAT or staging.

  - [Example] To check production behavior on the user’s branch, run the local app with production environment variables. Mock or block production writes and mock or emulate the rest.

  - [Example] For a missing capability in a work repo, file a `[Side][Recommended]` task. Fix it in a separate PR from the delivery.

  - [Example] A repository might lack a real environment outside production or a way to run locally with production environment variables.

  - [Example] Only a gap in the user's own harness (unix-utils) becomes a `[Harness]` item.

- [Instruction] Verify the delivery immediately after deployment for High and for Medium when prod-check intent is yes.
  - [Why] Only 7/7 verifies production behavior. The decision that depends on it cannot wait for a later report.

  - [Example] An after-deploy item scored 7/7 in a plan criterion's `Proofs` tree appears once under `Após o deploy` in the PR evidence.

  - [Example] The row format is item | required score, or `-` for an unscored action | before or after deploy | who checks | when.

  - [Example] The delivery report's Attention list reminds the human of checks they own, such as a terraform apply. Implement never runs those checks.

  - [Example] Every `PENDING AFTER DEPLOY` line maps to one row. Include `NOT PROVEN` items requiring post-deploy checks for High and for Medium with prod-check intent set to yes.

  - [Example] In after-deploy resume mode, implement runs AI-owned checks after the user says "merged/deployed" or when watch-pr tracks deployment via `gh run watch` with its opt-in deploy flag.

  - [Example] A failed check means the proof failed. The AI prepares a quick hotfix or a revert and waits for the user's decision.
