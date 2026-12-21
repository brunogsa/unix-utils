# Prepare shared proof

The coordinator completes this phase before starting review workers. Use the pinned repository, reviewed SHA, merge-base SHA, risk tier, and review mode from the caller.

## Build the inventory

Find the checks and proof the repo requires for this change in its docs, task definitions, CI configuration, and declared test runner.
Include the proof required for the [risk tier](review-proof.md#tier-required-proof).
For each check, record its purpose, working directory, exact command arguments, scope, and nonsecret fixture or service identity.

For each relevant proof in the plan, copy the artifact description, Planned Evidence Score and method, Required Score and category, and any review question or after-deploy commitment. Cite the plan location.

If no plan is available, derive the required items and scores from [proof-standards](../../proof-standards/SKILL.md) and the risk tier.
Record that no planned score is available. Keep the target scores for the reviewer even when evidence is missing.

If several reviewers need the same run, use one inventory row. For example, share both test results and coverage from one command.
Check metrics requirements before scheduling a run. Running the same checker with the base configuration and the reviewed configuration counts as two different inputs.

Record why any checks or inputs are missing.
For each entry in `<RUN_DIR>/validation-inventory.md`, give the result and full paths to the receipt and log, or explain why proof is unavailable.
Give every worker that inventory, including on retries and repeated reviews.

## Local checkout

Use a clean checkout of the pinned SHA. If the review includes uncommitted edits, state that receipts cover only committed files.
Run the checks under the gate's [headroom and heavy-command rules](../../quality-gate/SKILL.md).

Keep mutation testing disabled in quality-gate. Mark proof as unavailable if the machine lacks capacity or another problem prevents the run.

```sh
python3 <proof-review-dir>/scripts/run-check-once.py \
  --run-dir <RUN_DIR> --cwd <checkout-cwd> --commit <REVIEWED> \
  --scope <scope> --environment <environment> -- <exact argv>
```

The [check runner](../scripts/run-check-once.py) stores one receipt and full log per repository, checkout working directory, commit, command, scope, and environment.

For receipt maintenance, see the [atomic writer](../scripts/atomic_write.py) and [runner tests](../scripts/tests/).

Pass identical inputs for identical checks. Even a failed check gets a receipt.

Read the receipt's exit code and problem field to tell whether the check failed or the result is unavailable.

If a check fails, reproduce the failure at the pinned merge base in one clean worktree of the same repository.

Use the same scope, command and fixture. If the fixture cannot match or the revisions are identical, explain why baseline proof is unavailable.

Supply `--base-cwd <base-cwd> --base-commit <BASE_SHA>` before the `--` separator to request a baseline receipt when the reviewed check is red.
The runner lists the baseline separately. Its exit status still represents the reviewed check.

When a check fails in pinned CI but passes locally, use the CI log to identify the failure.

Run the equivalent command at the merge base once if feasible. Record any mismatch or missing baseline proof. Never guess whether the failure predates the change.

## GitHub PR

Read the caller's pinned `ci-evidence.json`. Match its `repository` and `reviewed_commit` to the snapshot, then read check runs, statuses, and any available logs.

To compare with the baseline, read the separate CI artifact for the pinned merge-base SHA. Match the original check and its failure signatures.

Inspect the repository without changing it. Identify the changed behavior each required check exercises.

Fetch the log of a successful job if the result alone leaves its command or scope unclear.
Verify the actual checkout SHA because a workflow can override the checkout ref.
For a GitHub merge commit, confirm that it includes the reviewed head and record the merge SHA as the execution SHA.

Use that check for behavior the merge still exercises. Flag any relevant differences from the reviewed tree.

For each LCOV report, verify the workflow, checkout SHA, suite, working directory, and shard scope before using it.

Record the report’s path, the root of the source tree that produced it and the files it covers in the inventory.

Map absolute paths using the verified checkout root of the job that produced the report.

Combine reports from complementary shards only when they cover the same pinned source and the known set of shards.

Separate lines the run never measured from lines it measured and found uncovered.

At any tier, stop once CI supplies every required item.
Carry remaining gaps to the [targeted local fallback](../../pr-review/SKILL.md).

Use the same pinned inventory for metrics and proof. Include local receipts and identify what the checks left out.
