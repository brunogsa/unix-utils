# Delivery proof

## Proof before merge

- [Instruction] Include complete redacted commands, payloads and outputs in evidence, verification and reproduction artifacts even when they exceed prose limits.
  - [Why] A reader cannot reproduce a check from a truncated command or result.

- [Instruction] Before merge, run the service and infrastructure locally. Use production-like environments or mocks for external systems.
  - [Why] Mocking or emulating every external system caps the score at 5/7 because the responses reflect the mock's design.

  - [Example] A production-like environment must be remote, such as a QA sandbox or read-only production. A mock replaying captured real responses still counts as mocked.

- [Instruction] Record each agreed proof shortfall as a nonblocking Important finding using `NOT PROVEN: <item> - actual <N>/7 or unassessed, required <M>/7 - <why>` in delivery records.
  - [Why] The score on a `NOT PROVEN` item tells readers how much of the agreed proof the check established.

  - [Example] `NOT PROVEN: Protheus readback - actual 4/7, required 6/7 - no Protheus sandbox reachable`.

  - [Example] The delivery report carries the shortfall in the scenario fence. [PR evidence](../../pr-proof-section/SKILL.md) shows the actual and required scores.

- [Instruction] In delivery records, label a check that only runs after merge `PENDING AFTER DEPLOY: <item> - required score <N>/7 - <who checks, when>`.
  - [Why] A check that cannot run yet has no failure to report.

  - [Example] [PR evidence](../../pr-proof-section/SKILL.md) shows the required score, the owner, and when the check runs.

  - [Example] An after-deploy action with no proof score, such as a terraform apply, reads `PENDING AFTER DEPLOY: <action> - <who, when>`.

  - [Example] A 6/7 Observability alarm check remains pending when the repo deploys to stage only after merge.

  - [Example] In that repo, a real-account `terraform plan` still earns 6/7 for Infra before merge. Only the post-apply read remains pending.

- [Instruction] Raise an Important finding when the PR evidence omits an agreed post-deploy check, its owner, or its timing.
  - [Why] A check without an owner and timing can be missed after deployment.

  - [Example] A colleague's PR can show QA evidence in the author's format. Pending checks list owner and timing in that format, with or without the `PENDING AFTER DEPLOY` marker.

- [Instruction] For a test written under the [TDD chain](../../test-driven-development/SKILL.md), record the verifier's RED commit and RED log plus the GREEN commit.
  - [Why] The RED commit and its raw log show the test failed for the intended reason before the code existed.

  - [Example] TDD done outside the chain keeps `(commit1, red test title + failure reason)` plus `(commit2, green test title)`.

## Tier, choice and the unavailable chain

- [Instruction] Check every agreed proof on all `rate-change-risk` tiers, including Low. Require 7/7 only for High or for Medium with recorded prod-check intent set to yes.
  - [Why] The user chooses proof before knowing the risk tier. The tier changes the depth required for the same list.

  - [Example] The human's proof decision in brainstorm-how or to-plan records a prod-check intent, yes or no, for every delivery.

  - [Example] Low never requires 7/7.

  - [Example] A Low 6/7 stage check that runs only after merge reads `PENDING AFTER DEPLOY` with an after-deploy leaf in its criterion's `Proofs` tree.

  - [Example] A Low item with no after-merge proof falls back to the next-best pre-merge proof and stays `NOT PROVEN`.

- [Instruction] Propose proof items and cite the closest catalog rows. Let the user adjust and confirm the list, then record it in the spec or plan.
  - [Why] An agreed list lets reviewers check whether each item has evidence or a recorded gap.

  - [Example] The AI proposes proof from the end user's perspective during the spec stages. It proposes proof during planning only if the spec lacks an agreed list.

- [Instruction] For each agreed pre-merge check, follow the proof-unavailable chain in order. Attempt proof before merge, file the missing repository capability, try the next-best proof and record `NOT PROVEN`.
  - [Why] Each step follows a failed attempt at the previous one, so the record identifies the gap before accepting it.

  - [Example] Infra gets a score of 6/7 from a pre-prod/UAT/stage environment or the real account (`terraform plan`); Observability only from the alarm reproduced in a pre-prod/UAT/stage environment.

  - [Example] A prod-behavior check can run on the user's own branch with the local app's env vars set to prod's, prod writes mocked or blocked, and the rest mocked or emulated.

  - [Example] A missing ability is a `[Side][Recommended]` task in a work repo, fixed in a PR apart from the delivery's.

  - [Example] Missing abilities: no real non-prod environment, and no local run with prod env vars.

  - [Example] Only a gap in the user's own harness (unix-utils) becomes a `[Harness]` item.

- [Instruction] Verify the delivery immediately after deployment for High and for Medium when prod-check intent is yes.
  - [Why] Only 7/7 verifies production behavior. The decision that depends on it cannot wait for a later report.

  - [Example] An after-deploy item scored 7/7 in a plan criterion's `Proofs` tree appears once under `Após o deploy` in the PR evidence.

  - [Example] Each row reads: item | required score, or `-` for an unscored action | before or after deploy | who checks | when.

  - [Example] The delivery report's Attention list reminds the human of checks they own, such as a terraform apply. Implement never runs those checks.

  - [Example] Every `PENDING AFTER DEPLOY` line maps to one row. Include `NOT PROVEN` items requiring post-deploy checks for High and for Medium with prod-check intent set to yes.

  - [Example] In after-deploy resume mode, implement runs AI-owned checks after the user's "merged/deployed" message or when watch-pr's opt-in deploy flag follows the deployment with `gh run watch`.

  - [Example] A failed check means the proof failed. The AI prepares a quick hotfix or a revert and waits for the user's decision.
