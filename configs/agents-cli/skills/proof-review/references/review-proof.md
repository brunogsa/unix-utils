# Judge prepared proof

Use [proof-standards](../../proof-standards/SKILL.md) for every agreed proof item. Review the final inventory for the pinned revision. Report proof findings without applying fixes.

## 1. Check the reviewed evidence

Match receipts to the repository, commit, command, working directory, scope, and environment in the inventory.
Use the full log and exit status. For GitHub PRs, use CI evidence pinned to the reviewed commit.

- Raise one Recommended finding when the repository declares no lint, type, or unit check. First read how the coordinator searched for checks in the inventory.

- Raise one Important finding for a declared checker whose proof is missing, stale, or unavailable.

Assign an Actual Evidence Score to every inventory item. Include catalog requirements when no plan is available.
Use the seven-point scale in proof-standards and only evidence you have inspected.
Cite the artifact or run, execution SHA, and the observation that proves the claimed behavior.

Check that evidence applies to the change, is current and includes any required baseline comparison.
A plan, a claim, a CI badge, or a test count alone cannot establish an actual score.
When evidence is missing, stale, or insufficient to judge its level, record `Actual Evidence Score: unassessed` and explain why.

Compare the actual score with the required score and, when available, the planned score.
Explain any shortfall against the plan even when the evidence meets the required score.
For agreed checks that can run only after merge in stage or production, record `PENDING AFTER DEPLOY` with their owner and timing until they can run.

For other items below the required score or with an unassessed actual score, raise one Important `NOT PROVEN` finding per item and identify the missing observation.
Raise a Recommended finding when the evidence meets the required score but falls short of the plan.

## 2. Compare red checks with baseline evidence

Read the coordinator's baseline evidence at the pinned merge base. For PRs, prefer matching CI evidence.
Use a targeted local baseline receipt only when the inventory confirms the same command, test scope and fixture.

Use the supplied CI log when CI failed and the local check passed.

Match failures by file and test name or by lint rule and file. Count each kind of finding separately for each checker.

- Raise one Important `[Pre-Existing]` finding naming the base SHA for failures proved at both revisions.

- Raise one Important finding for failures seen only in the reviewed change or when comparable baseline evidence is unavailable. Include failed CI checks even when you cannot identify the failure.

## Tier-required proof

| Risk tier | Minimum review evidence |
| --- | --- |
| Low | CI badges for the checkers CI runs and verbatim results for any other checker. |
| Medium | One real run of the changed path with verbatim results. |
| High | A production-like end-to-end run of every scenario with external services mocked and verbatim results. |

Judge every inventory item at every tier. The tier sets how much a real run must cover. Raise one Important finding per `NOT PROVEN` item.

Raise an Important finding if a required real run lacks an end-to-end harness or environment, fails before exercising the change, or lacks adequate pinned CI or local evidence.

At Low risk, an unavailable real run alone does not warrant a finding under this rule.

## 3. Return findings and evidence

Write `<RUN_DIR>/proof-review_<run-id>.md` with findings or a no-findings result.
Write `<RUN_DIR>/evidence-section_<run-id>.md` with the reviewed SHA and the verbatim outputs for available reviewed and baseline runs.
For every proof item, including successes, record the Actual Evidence Score (N/7 or unassessed), the planned score when available, and the required score and category.
Include the evidence and explain any shortfall or unavailable result as described above. Pass both paths to the coordinator.
