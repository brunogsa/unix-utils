# Judge prepared proof

Use [proof-standards](../../proof-standards/SKILL.md) for every agreed proof item. Review the final inventory for the pinned revision. Proof findings are report-only.

## 1. Check the reviewed evidence

Match receipts to the repository, commit, command, working directory, scope, and environment in the inventory. Use the full log and exit status. For GitHub PRs, use CI evidence pinned to the reviewed commit.

- Raise one Recommended finding when the repository declares no lint, type, or unit check. Read the inventory's discovery evidence before deciding.

- Raise one Important finding for a declared checker whose proof is missing, stale, or unavailable.

For every proof item in the inventory, including catalog requirements when no plan is available, assign its Actual Evidence Score on the seven-point scale in proof-standards from evidence you have inspected. Cite the artifact or run, execution SHA, and the observation that proves the claimed behavior.

Check relevance, freshness, and any required baseline comparison. A plan, a claim, a CI badge, or a count of tests alone cannot establish an actual score for a proof item. Record `Actual Evidence Score: unassessed` when evidence is missing, stale, or insufficient to judge its level, with the reason.

Compare the actual score with the required score and, when available, the planned score. Explain any shortfall against the plan even when the required score is met. Mark agreed checks that can only run after merge, in stage or production, `PENDING AFTER DEPLOY` with their owner and timing until they can run.

For other items below the required score or with an unassessed actual score, raise one Important `NOT PROVEN` finding per item and identify the missing observation. Raise a Recommended finding for a planned shortfall when the required score is met.

## 2. Compare red checks with baseline evidence

Read the coordinator's baseline evidence at the pinned merge base. For PRs, prefer matching CI evidence. Use a targeted local baseline receipt only when the inventory confirms the same command, test scope and fixture. Use the supplied CI log when CI is red and a local check passed.

Match failures by file and test name or by lint rule and file. Count findings per checker per kind.

- Raise one Important `[Pre-Existing]` finding naming the base SHA for failures proved at both revisions.

- Raise one Important finding for failures shown only in the reviewed change or when comparable baseline evidence is unavailable. A red CI check with no identifiable failure still qualifies.

## Tier-required proof

| Risk tier | Minimum review evidence |
| --- | --- |
| Low | CI badges for the checkers CI runs and verbatim results for any other checker. |
| Medium | One real run of the changed path with verbatim results. |
| High | A production-like end-to-end run of every scenario with external services mocked and verbatim results. |

Judge every inventory item at every tier. The tier sets the minimum real-run depth. Raise one Important finding per `NOT PROVEN` item.

Raise an Important finding when a tier-required real run lacks an end-to-end harness or environment, fails before exercising the change, or has no adequate pinned CI or local evidence. An unavailable Low-tier real run alone raises no tier finding.

## 3. Return findings and evidence

Write `<RUN_DIR>/proof-review_<run-id>.md` with findings or a no-findings result. Write `<RUN_DIR>/evidence-section_<run-id>.md` with the reviewed SHA and the verbatim outputs for available reviewed and baseline runs. For every proof item, including successes, record the Actual Evidence Score (N/7 or unassessed), the planned score when available, the required score and category, and the evidence and shortfall reasoning above. Include unavailable reasons. Pass both paths to the coordinator.
