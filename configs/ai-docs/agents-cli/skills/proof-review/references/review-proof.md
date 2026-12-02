# Judge prepared proof

Use [evidence-standards](../../evidence-standards/SKILL.md) for every agreed proof item. Review the final inventory for the pinned revision. Proof findings are report-only.

## 1. Check the reviewed evidence

Match receipts to the repository, commit, command, working directory, scope, and environment in the inventory. Use the full log and exit status. For GitHub PRs, use CI evidence pinned to the reviewed commit.

- Raise one Recommended finding when the repository declares no lint, type, or unit check. Read the inventory's discovery evidence before deciding.

- Raise one Important finding for a declared checker whose proof is missing, stale, or unavailable.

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

Judge every agreed proof item at every tier. The tier sets the minimum real-run depth. Raise one Important finding per `NOT PROVEN` item.

Raise an Important finding when a tier-required real run lacks an end-to-end harness or environment, fails before exercising the change, or has no adequate pinned CI or local evidence. An unavailable Low-tier real run alone raises no tier finding.

## 3. Return findings and evidence

Write `<RUN_DIR>/proof-review_<run-id>.md` with findings or a no-findings result. Write `<RUN_DIR>/evidence-section_<run-id>.md` with the reviewed SHA and the verbatim outputs for available reviewed and baseline runs. Include unavailable reasons. Pass both paths to the coordinator.
