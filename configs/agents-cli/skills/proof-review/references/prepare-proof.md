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

## Focused checks

For [PR reviews](#github-pr), use pinned CI first. Limit local work to [authorized targeted fallback](../../pr-review/SKILL.md) for remaining gaps. Never expand fallback to a full suite.

Run permitted cheap checks for affected behavior before dispatch. On [repair rounds](../../reviewer-standards/SKILL.md), target the selected repairs and affected callers. Account for every required check on the current revision before approval.

Share current results through one inventory. Where policy permits earlier deterministic evidence, record the original revision, exact command, status, log and artifacts.

Borrow the comparison from [Bazel remote caching](https://bazel.build/remote/caching). Verify identical commands and inputs, including transitive dependencies, configuration, tools, fixtures and environment. Record how you verified that the output artifacts still apply and remain intact.

Before launch, one coordinator groups enabled gates' requirements. Skip disabled [repo-green gates](../../implement/SKILL.md), including developer opt-outs. When [local full-suite policy](../../test-standards/SKILL.md) rules out a full run, use focused local tests and PR CI for the suite when available.

When required and locally eligible, run the full suite once on the final integrated revision before delivery through [check-once](../SKILL.md#run-one-check-with-check-once). Share its original receipt and complete log directly with each consumer.

Each gate independently checks the runner's pinned execution identity against its requirements and verifies coverage in the log. Separate tool calls can change the environment hash. Never strip inputs or relabel receipts to force a match.

On changed inputs, uncertain coverage or missing revision-specific proof, rerun through the authorized route. If blocked, report the gap. Preserve mandatory earlier checks, baseline comparisons and retries. Revalidate after edits.

## Local checkout

Use a clean checkout of the pinned SHA. If the review includes uncommitted edits, state that receipts cover only committed files.
Run the checks under the gate's [headroom and heavy-command rules](../../quality-gate/SKILL.md).

Skip mutation testing during proof preparation for quality-gate. The coordinator handles mutation testing separately under its metrics policy.

Mark proof as unavailable if the machine lacks capacity or another problem prevents the run.

For each distinct execution required at the reviewed SHA, use [check-once](../SKILL.md#run-one-check-with-check-once). Record its status and evidence paths in the inventory.

For receipt maintenance, see the [atomic writer](../scripts/atomic_write.py) and [runner tests](../scripts/tests/).

If a check fails, reproduce the failure at the pinned merge base in one clean worktree of the same repository.

Use the same scope, command and fixture. If the fixture cannot match or the revisions are identical, explain why baseline proof is unavailable.

For this comparison, add `--base-cwd <base-cwd> --base-commit <BASE_SHA>` before the runner's `--` separator. It runs the baseline only when the reviewed check fails.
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
