# Prepare shared proof

The coordinator completes this phase before starting review workers. Use the pinned repository, reviewed SHA, merge-base SHA, risk tier, and review mode from the caller.

## Build the inventory

Find the checks and proof the repo requires for this change in its docs, task definitions, CI configuration, and declared test runner.
Include the proof required for the [risk tier](review-proof.md#tier-required-proof).
For each check, record its purpose, working directory, exact command arguments, scope, and nonsecret fixture or service identity.

For each in-scope plan proof, copy the artifact description, Planned Evidence Score with its method, Required Score with its category, and any review question or after-deploy commitment. Cite the plan location.

If no plan is available, derive the required items and scores from [proof-standards](../../proof-standards/SKILL.md) and the risk tier.
Record that no planned score is available. Keep the target scores for the reviewer even when evidence is missing.

Use one inventory row when multiple consumers need the same run. For example, give both consumers the test results and coverage from one command.
Check metrics requirements before scheduling a run. Running the same checker with the base configuration and the reviewed configuration counts as two different inputs.

Record why any checks or inputs are missing.
For each entry in `<RUN_DIR>/validation-inventory.md`, give the result and full paths to the receipt and log, or explain why proof is unavailable.
Give every worker that inventory, including on retries and repeated reviews.

## Local checkout

Use a clean checkout of the pinned SHA. If the review includes uncommitted edits, state that the receipts cover only the committed tree.
Run the checks under the gate's [headroom and heavy-command rules](../../quality-gate/SKILL.md).
Keep mutation testing disabled in quality-gate. Record headroom refusals and other execution problems as unavailable proof.

```sh
python3 <proof-review-dir>/scripts/run-check-once.py \
  --run-dir <RUN_DIR> --cwd <checkout-cwd> --commit <REVIEWED> \
  --scope <scope> --environment <environment> -- <exact argv>
```

The runner stores one receipt and full log per repository, checkout working directory, commit, command, scope, and environment.
Pass identical inputs for identical checks. A red result still has a receipt.
Read the receipt's exit code and problem field to distinguish a red check from an unavailable result.

For a red check, reproduce the failure at the pinned merge base in one clean worktree of the same repository.
Match its scope, command, and fixture. If the fixture cannot match or the revisions are the same, record why baseline proof is unavailable.

Supply `--base-cwd <base-cwd> --base-commit <BASE_SHA>` before the `--` separator to request a baseline receipt when the reviewed check is red.
The runner lists the baseline separately. Its exit status still represents the reviewed check.

When a check fails in pinned CI but passes locally, use the CI log for its failure signature.
Run the equivalent base command once if feasible. Record any mismatch or unavailable base proof. Do not guess whether a failure predated the change.

## GitHub PR

Read the caller's pinned `ci-evidence.json`. Match its `repository` and `reviewed_commit` to the snapshot, then read check runs, statuses, and any available logs.
For a base comparison, read the separate CI artifact for the pinned merge-base SHA and match the original check's identity and failure signatures.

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
