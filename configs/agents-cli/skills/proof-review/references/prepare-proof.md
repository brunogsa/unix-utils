# Prepare shared proof

Before starting workers, the coordinator prepares proof using the caller's pinned repository, reviewed SHA, merge-base SHA, risk tier and review mode.

## Build the inventory

Find required checks and proof for this change in repo docs, task definitions, CI configuration and the declared test runner.
Include the proof required for the [risk tier](review-proof.md#tier-required-proof).
For each check, record its purpose, working directory, exact command arguments, scope, and nonsecret fixture or service identity.

For each relevant proof in the plan, copy the artifact description, Planned Evidence Score and method, Required Score and category, and any review question or after-deploy commitment. Cite the plan location.

Without a plan, derive required items and scores from [proof-standards](../../proof-standards/SKILL.md) and the risk tier.
Record that no planned score is available. Keep the target scores for the reviewer even when evidence is missing.

Use one inventory row per shared run. For example, share test results and coverage from one command.
Check metrics requirements before scheduling a run. Running the same checker with the base configuration and the reviewed configuration counts as two different inputs.

Record why any checks or inputs are missing.
For each entry in `<RUN_DIR>/validation-inventory.md`, give the result and full paths to the receipt and log, or explain why proof is unavailable.
Give every worker that inventory, including on retries and repeated reviews.

## Focused checks

For [PR reviews](#github-pr), use pinned CI first. Limit local work to [authorized targeted fallback](../../pr-review/SKILL.md) for remaining gaps. Never expand fallback to a full suite.

Before dispatch, run permitted cheap checks for affected behavior. On [repair rounds](../../reviewer-standards/SKILL.md), [choose a repair check](../SKILL.md#choose-a-repair-check) per original ID before each rerun or reuse. Account for every required check on the current revision before approval.

Share current results through one inventory. Apply [the reuse rules](../SKILL.md#before-each-check-or-retry) before every check or retry. Record the revision, exact command, status, log and artifacts.

Borrow the comparison from [Bazel remote caching](https://bazel.build/remote/caching). Explain how you verified transitive dependencies and artifact integrity.

Before launch, one coordinator groups enabled gates' requirements. Skip disabled [repo-green gates](../../implement/SKILL.md), including developer opt-outs. When [local full-suite policy](../../test-standards/SKILL.md) rules out a full run, use focused local tests and PR CI for the suite when available.

When required and locally eligible, run the full suite once on the final integrated revision before delivery through [check-once](../SKILL.md#run-one-check-with-check-once). Share its original receipt and complete log directly with each consumer.

Each gate independently checks the runner's pinned execution identity against its requirements and verifies coverage in the log. Separate tool calls can change the environment hash. Never strip inputs or relabel receipts to force a match.

On changed inputs, uncertain coverage or missing revision-specific proof, rerun through the authorized route. If blocked, report the gap. Preserve mandatory earlier checks, baseline comparisons and retries. Revalidate after edits.

## Local checkout

Use the assigned clean checkout at the pinned SHA. Leave the caller's checkout untouched. For uncommitted edits, disclose that receipts cover only commits.

Use [git-worktrees](../../git-worktrees/SKILL.md) with delegated slots for fresh checkouts and baseline comparisons. Standalone runs reserve peak capacity together. If queued or refused, report missing proof. Never substitute the main checkout.

Create and inspect clean detached worktrees at pinned commits in the same repository. Store logs and receipts outside disposable worktrees.

Apply [`/quality-gate shared-validation`](../../quality-gate/SKILL.md) and §3 headroom before checks and retries.

Skip mutation testing during proof preparation for quality-gate. The coordinator handles mutation testing separately under its metrics policy.

Mark proof unavailable when capacity or another issue blocks execution.

For each distinct execution required at the reviewed SHA, use [check-once](../SKILL.md#run-one-check-with-check-once). Record its status and evidence paths in the inventory.

For receipt maintenance, see the [atomic writer](../scripts/atomic_write.py) and [runner tests](../scripts/tests/).

Share one reserved clean detached checkout and receipt directory per pinned merge base. Run separate [check-once](../SKILL.md) calls for the reviewed SHA and base.

Use distinct external report paths per revision, command and fresh attempt. Keep paths stable for receipt reuse within each attempt. Preserve earlier logs and reports.

Avoid automatic `--base-cwd` comparisons. They can overwrite the reviewed JUnit report and bypass shared base receipts. For each failure without measured comparison evidence, reproduce it with the same focused command on the final SHA and pinned base.

Match behavior, scope, tools, environment and fixtures across revisions. Change only the output destination in the command. If revisions coincide or fixtures differ, report missing proof and leave attribution open.

Compare executed targets and failure lines. Use a full baseline only as a documented last resort when focused comparison cannot establish equivalence.

For pinned CI failures that pass locally, identify the failure in the CI log.

Use the same focused comparison for the CI failure when feasible. Report missing proof and leave attribution open.

Release detached checkouts through `git-worktrees` only after all consumers finish, evidence is saved and all writers stop. Preserve caller checkouts and report any retained path and reason.

## GitHub PR

Read the caller's pinned `ci-evidence.json`. Match its `repository` and `reviewed_commit` to the snapshot, then read check runs, statuses, and any available logs.

For baseline comparison, read the separate CI artifact for the pinned merge-base SHA. Match the original check and failure signatures.

Inspect the repository without changing it. Identify the changed behavior each required check exercises.

Fetch successful job logs when results leave commands or scope unclear.
Verify the actual checkout SHA because a workflow can override the checkout ref.
For a GitHub merge commit, confirm that it includes the reviewed head and record the merge SHA as the execution SHA.

Credit the check only for its execution SHA. Flag any relevant differences from the reviewed tree and record missing head-specific proof.

For each LCOV report, verify the workflow, checkout SHA, suite, working directory, and shard scope before using it.

Record each report’s path, source tree root and covered files in the inventory.

Map absolute paths using the producing job's verified checkout root.

Combine reports from complementary shards only when they cover the same pinned source and the known set of shards.

Distinguish unmeasured lines from measured uncovered lines.

At any tier, stop once CI supplies every required item.
Carry remaining gaps to the [targeted local fallback](../../pr-review/SKILL.md).

Use the same pinned inventory for metrics and proof. Include local receipts and identify what the checks left out.
