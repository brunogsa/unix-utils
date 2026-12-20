# Prepare shared proof

The coordinator completes this phase before starting review workers. Use the pinned repository, reviewed SHA, merge-base SHA, risk tier, and review mode from the caller.

## Build the inventory

Discover the repo's declared checks and proof for this change from its docs, task definitions, CI configuration, and declared test runner. Include the proof required for the [risk tier](review-proof.md#tier-required-proof). For each check record its purpose, working directory, exact command arguments, scope, and nonsecret fixture or service identity.

For each in-scope plan proof, copy the artifact description, Planned Evidence Score with its method, Required Score with its category, and any review question or after-deploy commitment. Cite the plan location. If no plan is available, derive the required items and scores from the [catalog](../../proof-standards/references/catalog.md) and risk tier. Record that no planned score is available. Preserve the target scores for the reviewer even when the corresponding evidence is missing.

Use one inventory row for multiple consumers of the same execution. For example, attach test results and coverage from one command to both consumers. Consult metrics requirements before scheduling a check. A checker run with base configuration has different inputs from a checker run with reviewed configuration.

Record absent checks and unavailable inputs with their reasons. Finish `<RUN_DIR>/validation-inventory.md` with the result and full receipt and log paths for each entry, or the reason proof is unavailable. Hand that inventory to every worker, including retries and repeated reviews.

## Local checkout

Use a clean checkout of the pinned SHA. State that its receipts cover the committed tree when the review includes uncommitted edits. Execute the inventory under the gate's [headroom and heavy-command rules](../../quality-gate/SKILL.md). Keep mutation testing disabled in quality-gate. Record headroom refusals and other execution problems as unavailable proof.

```sh
python3 <proof-review-dir>/scripts/run-check-once.py \
  --run-dir <RUN_DIR> --cwd <checkout-cwd> --commit <REVIEWED> \
  --scope <scope> --environment <environment> -- <exact argv>
```

The runner stores one receipt and full log per repository, checkout working directory, commit, command, scope, and environment. Pass identical inputs for identical checks. A red result still has a receipt. Read the receipt's exit code and problem field to distinguish a red check from an unavailable result.

For a red checker, reproduce its failure at the pinned merge base in one clean worktree of the same repository. Match its scope, command, and fixture. Record why baseline proof is unavailable when the baseline fixture cannot match or the revisions are the same.

Supply `--base-cwd <base-cwd> --base-commit <BASE_SHA>` before the `--` separator to have the runner prepare a baseline receipt when the reviewed check is red. The reply lists the baseline separately. The exit status still represents the reviewed check.

When pinned CI shows a red checker that passed locally, use the CI log for its failure signature and run the equivalent base command once if feasible. Record any mismatch or unavailable base proof rather than guessing whether a failure predated the change.

## GitHub PR

Read the caller's pinned `ci-evidence.json`. Match its `repository` and `reviewed_commit` to the snapshot, then read check runs, statuses, and any available logs. For a base comparison, read the separate CI artifact for the pinned merge-base SHA and match the original check's identity and failure signatures.

Use read-only inspection to map each required check to the changed behavior it exercises.
Fetch a successful job's log when its conclusion alone cannot establish its command or scope.
Verify the actual checkout SHA because a workflow can override the checkout ref.
For a GitHub merge commit, confirm that it includes the reviewed head and record the merge SHA as the execution SHA.
Use that check for behavior the merge still exercises and flag relevant differences from the reviewed tree.

For each LCOV report, verify the workflow, checkout SHA, suite, working directory, and shard scope before using it.
Record its path, producer source root and covered files in the inventory.
Map absolute paths using the verified producer checkout root.
Combine complementary shards only when the reports cover the same pinned source and the known shard set.
Distinguish unmeasured scope from lines measured as uncovered.

Finish with CI alone when it supplies every required item, at any tier.
Carry remaining gaps to the [targeted local fallback](../../pr-review/SKILL.md).
Use the same pinned inventory for metrics and proof, including local receipts and scope omissions.
