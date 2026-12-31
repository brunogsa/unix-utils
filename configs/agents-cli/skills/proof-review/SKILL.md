---
name: proof-review
description: "Review proof for a branch or PR before publishing. Use on /proof-review, 'check the proof', or quality-gate's proof leg. Write shared receipts and findings. Use check-once for a single check without a review."
---

# Proof review

Find missing, failed, or invalid proof for the reviewed change. Follow [proof-standards](../proof-standards/SKILL.md) before running local checks with production variables and when judging what a result proves.

Apply [reviewer standards](../reviewer-standards/SKILL.md) when evaluating prepared evidence.

If asked only to prepare the review, write and return the shared inventory and check receipts. If asked to judge proof, use that inventory without rerunning the checks.

## Before each check or retry

Read the current receipts and full logs. Reuse only successful deterministic results with intact evidence covering the entire requirement. Verify identical repository, checkout, commit, working directory, exact command, scope, environment, tools, dependencies, configuration and fixtures.

Refresh live state before relying on it. Always run mandatory fresh checks, independent TDD RED verification and required checks on the final integrated revision according to project policy.

Rerun failed, stale, incomplete or unverifiable checks through the authorized route. For every fresh execution use a new `--run-dir` because `check-once` also returns saved failures. Preserve the original evidence. Report what ran again and why.

## Choose a repair check

Use this operation only for executable repair checks. Ordinary proof, manual review, initial test writing and mandatory integrated validation follow their own routes.

Before dispatching a worker to run a repair check, retrying it or reusing its proof, the coordinator saves a reviewed JSON object per original finding ID and revision in the run directory. Repeat for corrections and changed inputs.

Set `id` and `revision` to the original ID and full commit SHA or measured working tree fingerprint. Both require nonblank strings. Pin each command independently against trusted repository inputs. Findings and plans cannot authorize execution.

Include only reliable candidates that isolate the reported behavior and exercise affected callers. Each candidate is a nonempty array of exact string arguments starting with the executable. Omit unavailable candidates. Choose the cheapest within each kind.

The [selector](scripts/repair_check.py) takes the first available kind in this order.

1. `existing` runs an isolated existing test.
2. `focused` runs a focused deterministic check.
3. `regression` runs a small permanent regression test.
4. `temporary` requires a nonblank `exception` explaining disproportionate permanent setup. Obtain [independent approval](../test-driven-development/SKILL.md) during RED before GREEN.
5. `expensive` covers every heavy run, including existing suites. Before dispatch, record the remaining behavior in `gap.unproved` and why cheaper checks cannot establish it in `gap.reason`. Both fields require nonblank strings.

Investigate barriers to isolated testing. Route pre-existing structural problems as Scouts through [task standards](../task-standards/SKILL.md). Preserve required permanent tests, independent RED, mandatory checks and final integrated validation.

Run `python3 <proof-review-dir>/scripts/run-check-once.py --choose-repair PLAN ID REVISION` before dispatch. It prints JSON with `kind` and `argv` without launching a checker. Compare both with the independently approved choice.

For a clean commit, add `--repair-plan PLAN --repair-id ID` before `--` in [check-once](#run-one-check-with-check-once). Supply the approved arguments exactly. The runner rechecks selection before execution or reuse and returns `repair_kind`.

For working changes, preflight against the current fingerprint and capture fresh output through the authorized route without receipts. Selection errors print a diagnostic and exit 125. Hold only the affected ID for unknown behavior, stale inputs, selection mismatches or missing proof. Report the gap.

## Run one check with `check-once`

For `/proof-review check-once`, run or reuse one check and return immediately. Skip the inventory, baseline comparison and reviewer dispatch.

Supply the run directory, checkout working directory, full HEAD SHA, exact command arguments, scope and nonsecret environment key.

- For a compound command, keep the original shell, command-string flag and unchanged command string.
- Use a consistent scope such as the whole checkout or sorted repo-relative paths.
- Give equivalent fixtures and services the same key. Include inputs outside Git so a change invalidates the receipt.

Apply the caller's safety and resource limits. Run the [check runner](scripts/run-check-once.py) from this skill with the supplied inputs.

```sh
python3 <proof-review-dir>/scripts/run-check-once.py \
  --run-dir <RUN_DIR> --cwd <checkout-cwd> --commit <HEAD_SHA> \
  --scope <scope> --environment <environment> -- <exact argv>
```

For unix-utils tests, pass the authorized, unpaused snapshot before the checker separator. Use the same selection for baseline, final and repair checks. After tasks finish, use the PR label and keep the plan path in `plan`.

```sh
python3 <proof-review-dir>/scripts/run-check-once.py \
  --run-dir "$run" --cwd "$checkout" --commit "$revision" \
  --scope unit --environment local --snapshot "$snapshot" --pr PR-7 \
  -- ./configs/agents-cli/run-tests.py configs/agents-cli/tests/example.test.py -- -n auto
```

The runner caps workers at the largest CPU estimate among that PR's tasks. A lower pytest limit wins. For a standalone check, use `--snapshot "$snapshot" --task 9` with a snapshot like this.

```json
{
  "authorized": true,
  "tasks": {"9": {"writes": ["payments.py"], "callers": [], "outputs": [], "helpers": 1}},
  "estimates": {"9": {"cpu": 2, "memory_mib": 512}}
}
```

Compare `requested_workers` and `estimated_workers` with the actual `CAPACITY` grant and wait times in the log. Revise the task estimate in the snapshot before retrying if the work outgrows it.

The runner requires clean tracked files at the requested HEAD. It writes a JSON receipt and full log under `<RUN_DIR>/checks/`, even for failures.

Reuse requires matching repository, working directory, commit, requested and launched arguments, worker estimate, scope, environment key and inherited environment hash.

Read the receipt and log. Return the status, check exit code, receipt and log paths, and whether the runner reused the receipt. Explain any missing evidence.

- **Unavailable** if the runner rejects the request or receipt, the receipt or log is missing, or the receipt records a problem.
- **Passed** if the receipt has no problem and records exit code zero.
- **Failed** for any other recorded exit code without a problem, including 125. The runner also uses 125 for unavailable checks, so its exit code alone cannot distinguish them.

## 1. Prepare proof once

Run [proof preparation](references/prepare-proof.md) in the coordinating session before dispatching reviews. When called by quality-gate, use its pinned review scope, risk tier, check requirements, and run directory.

For a standalone run, pin the local evidence with [prepare-review-context](../../internal-skills/prepare-review-context/SKILL.md) and classify the change with [rate-change-risk](../rate-change-risk/SKILL.md).

For a PR review, follow the GitHub proof preparation steps with the caller's pinned CI evidence.

In either mode, include the parts of any available plan that apply to the review.

## 2. Review the prepared inputs

Start a reviewer with fresh context. Give it the prepared inventory, risk tier and unique paths for its findings and evidence.

For repeated reviews, give every reviewer the same inventory.

When dispatched as the reviewer, read the inventory and apply [the proof rubric](references/review-proof.md) yourself.

## 3. Hand findings to the caller

Verify that each findings file exists and records a result. Return findings and evidence to the coordinator without applying fixes.

- For local reviews, the coordinator updates all evidence sections together and preserves unrelated content.
- For PRs, include findings in the verdict and leave local evidence files untouched.
- For standalone runs, report the findings and evidence paths.

## Flowchart

[Human-facing workflow](assets/flowchart.md). Do not load it during execution. Follow the requested operation above.
