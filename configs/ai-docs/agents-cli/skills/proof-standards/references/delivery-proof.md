# Delivery proof

## Proof before merge

- [Instruction] Run the before-merge real run as the local service plus local infra, with external systems pointed at prod-like environments or mocked.
  - [Why] A run with every external mocked or emulated reaches a score of 5/7 only, since a mock answers what its author wrote.

  - [Example] Prod-like means a non-local environment only: a QA sandbox, or prod read-only. A mock replaying captured real responses still counts as mocked.

- [Instruction] Record each agreed proof shortfall as a nonblocking Important finding using `NOT PROVEN: <item> - actual <N>/7 or unassessed, required <M>/7 - <why>` in delivery records.
  - [Why] Without the score, `NOT PROVEN` says only that proof is missing, not how far it got.

  - [Example] `NOT PROVEN: Protheus readback - actual 4/7, required 6/7 - no Protheus sandbox reachable`.

  - [Example] The delivery report carries the shortfall in the scenario fence. [PR evidence](../../pr-proof-section/SKILL.md) shows the actual and required scores.

- [Instruction] In delivery records, label a check that only runs after merge `PENDING AFTER DEPLOY: <item> - required score <N>/7 - <who checks, when>`.
  - [Why] A check not yet runnable is not a failed proof, so it raises no finding.

  - [Example] [PR evidence](../../pr-proof-section/SKILL.md) shows the required score, the owner, and when the check runs.

  - [Example] An after-deploy action with no proof score, such as a terraform apply, reads `PENDING AFTER DEPLOY: <action> - <who, when>`.

  - [Example] A pending 6/7 check applies in a repo that applies to stage only after merge, such as an Observability alarm.

  - [Example] Infra in that repo still reaches a score of 6/7 before merge through the real-account `terraform plan`; only its post-apply read is pending.

- [Instruction] Raise an Important finding when the PR evidence omits an agreed post-deploy check, its owner, or its timing.
  - [Why] A check without an owner and timing can be missed after deployment.

  - [Example] A colleague's PR can show QA evidence in the author's format. Pending checks list owner and timing in that format, with or without the `PENDING AFTER DEPLOY` marker.

- [Instruction] Record the proof of a test written under the [TDD chain](../../test-driven-development/SKILL.md) as the verifier's RED commit with its RED log, plus the GREEN commit.
  - [Why] The RED commit and its raw log show the test failed for the intended reason before the code existed.

  - [Example] TDD done outside the chain keeps `(commit1, red test title + failure reason)` plus `(commit2, green test title)`.

## Tier, choice and the unavailable chain

- [Instruction] Check the agreed proof list on every `rate-change-risk` tier, Low included, and require a score of 7/7 only on High, or on Medium whose recorded prod-check intent is yes.
  - [Why] Tier scales depth, but the agreed list holds on every tier, and the tier is unknown when the intent is decided.

  - [Example] The human's proof decision in brainstorm-how or to-plan records a prod-check intent, yes or no, for every delivery.

  - [Example] Low is never asked for a score of 7/7.

  - [Example] A Low 6/7 stage check that runs only after merge reads `PENDING AFTER DEPLOY` with an after-deploy leaf in its criterion's `Proofs` tree.

  - [Example] A Low item with no after-merge proof falls back to the next-best pre-merge proof and stays `NOT PROVEN`.

- [Instruction] Propose the delivery's proof items with the closest catalog rows cited, let the user adjust and confirm them, and record the agreed list in the spec or plan.
  - [Why] Proof is chosen per delivery, which makes the later check mechanical: each agreed item is delivered or marked.

  - [Example] The AI proposes in the spec stages from the final user's view, and in the plan stages only when the spec records no agreed list.

- [Instruction] Apply the proof-unavailable chain to every agreed before-merge item in this order: prove before merge, file the repo's missing ability, fall back to the next-best proof, write `NOT PROVEN`.
  - [Why] Each later step is reached only after the earlier one failed, so a gap is filed before it is accepted.

  - [Example] Infra gets a score of 6/7 from a pre-prod/UAT/stage environment or the real account (`terraform plan`); Observability only from the alarm reproduced in a pre-prod/UAT/stage environment.

  - [Example] A prod-behavior check can run on the user's own branch with the local app's env vars set to prod's, prod writes mocked or blocked, and the rest mocked or emulated.

  - [Example] A missing ability is a `[Side][Recommended]` task in a work repo, fixed in a PR apart from the delivery's.

  - [Example] Missing abilities: no real non-prod environment, and no local run with prod env vars.

  - [Example] Only a gap in the user's own harness (unix-utils) becomes a `[Harness]` item.

- [Instruction] On a High delivery, or a Medium one with prod-check intent yes, run a verification just after the deploy.
  - [Why] A score of 7/7 is the only proof of prod behavior, and the decision it feeds cannot wait for a later report.

  - [Example] An after-deploy item scored 7/7 in a plan criterion's `Proofs` tree appears once under `Após o deploy` in the PR evidence.

  - [Example] Each row reads: item | required score, or `-` for an unscored action | before or after deploy | who checks | when.

  - [Example] A row a human checks, such as a terraform apply, is listed in the delivery report's Attention list as a reminder, and implement never runs it.

  - [Example] Every `PENDING AFTER DEPLOY` line maps to one such row, whatever the tier, and so does a `NOT PROVEN` item that needs a post-deploy check on High or Medium-with-intent-yes.

  - [Example] implement's after-deploy resume mode runs the rows the AI checks, started by the user's "merged/deployed" message or by watch-pr's opt-in deploy flag following the deploy workflow with `gh run watch`.

  - [Example] A failed check becomes a failed proof; the AI prepares a quick hotfix or a revert and waits for the user's decision.
