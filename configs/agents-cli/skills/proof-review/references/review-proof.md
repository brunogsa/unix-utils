# Judge prepared proof

Use [proof-standards](../../proof-standards/SKILL.md) for every agreed proof item. Review the final inventory for the pinned revision. Report proof findings without applying fixes.

## 1. Check the reviewed evidence

Match each receipt to the inventory's repository, commit, command, working directory, scope and environment. Inspect the full log and exit status.

For [earlier deterministic evidence](prepare-proof.md#focused-checks), verify applicability independently. Require current execution when coverage is uncertain or a receipt must match the reviewed SHA.

For GitHub PRs, use CI evidence pinned to the reviewed commit.

- Raise one Recommended finding when the repository declares no lint, type, or unit check. First read how the coordinator searched for checks in the inventory.

- Raise one Important finding for a declared checker whose proof is missing, stale, or unavailable.

Score every item using the seven-point scale and the evidence you inspected. Without a plan, use the category minimums. Cite the artifact or run, execution SHA and observation supporting the claim.

Confirm the evidence covers this change and any required baseline comparison. Plans, claims, CI badges and test counts alone cannot establish a score.

For missing, stale or inconclusive evidence, record `Actual Evidence Score: unassessed` and explain why.

Compare the actual score against the required score and any planned score. Explain every shortfall.

Keep agreed checks that can run only after merge in staging or production `PENDING AFTER DEPLOY` until runnable. Include the owner and timing.

When reviewing a PR, raise an Important finding for an omitted post-deploy check, owner or timing. Accept the author's format if it supplies all three.

For other items below the required score or with an unassessed actual score, raise one Important `NOT PROVEN` finding per item and identify the missing observation.

Raise a Recommended finding when the evidence meets the required score but falls short of the plan.

## 2. Compare red checks with baseline evidence

At the pinned merge base, prefer the coordinator's matching CI results for PRs. Accept a local baseline only when the command, test scope and fixture match the inventory.

Use the supplied CI log when CI failed and the local check passed.

Match failures by file and test name or by lint rule and file. Count each kind of finding separately for each checker.

- Raise one Important `[Pre-Existing]` finding naming the base SHA for failures proved at both revisions.

- Raise one Important finding for failures seen only in the reviewed change or when comparable baseline evidence is unavailable. Include failed CI checks even when you cannot identify the failure.

## Tier-required proof

| Risk tier | Minimum review evidence |
| --- | --- |
| Low | CI badges for the checkers CI runs and verbatim results for any other checker. |
| Medium | One real run of the changed path with verbatim results. |
| High or failed assessment (`Unknown`) | A production-like end-to-end run of every scenario with external services mocked and verbatim results. |

Check every agreed item, including Low risk items. A run that meets the tier requirement can still fall short of the agreed proof. Report each gap once.

Raise an Important finding if a required real run lacks an end-to-end harness or environment, fails before exercising the change, or lacks adequate pinned CI or local evidence.

At Low risk, an unavailable real run alone does not warrant a finding under this rule.

## 3. Return findings and evidence

Return both paths to the coordinator.

- `<RUN_DIR>/proof-review_<run-id>.md` contains the findings or a no-findings result.
- `<RUN_DIR>/evidence-section_<run-id>.md` contains the reviewed SHA and verbatim outputs for available reviewed and baseline runs.

For every item, including successes, include the evidence, category, required score, planned score when available and Actual Evidence Score out of seven or `unassessed`. Explain gaps and unavailable results.
