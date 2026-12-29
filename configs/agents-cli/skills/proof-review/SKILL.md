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

The runner requires clean tracked files at the requested HEAD. It writes a JSON receipt and full log under `<RUN_DIR>/checks/`, even for failures.

It reuses a receipt only when the repository, working directory, commit, arguments, scope, environment key and inherited environment hash match.

Read the receipt and log. Return the status, check exit code, receipt and log paths, and whether the runner reused the receipt. Explain any missing evidence.

- **Unavailable** if the runner rejects the request or receipt, the receipt or log is missing, or the receipt records a problem.
- **Passed** if the receipt has no problem and records exit code zero.
- **Failed** for any other recorded exit code without a problem, including 125. The runner also uses 125 for unavailable checks, so its exit code alone cannot distinguish them.

## 1. Prepare proof once

Run [proof preparation](references/prepare-proof.md) in the coordinating session before dispatching reviews. When called by quality-gate, use its pinned review scope, risk tier, check requirements, and run directory.

For a standalone run, pin the local evidence with [prepare-review-context](../prepare-review-context/SKILL.md) and classify the change with [rate-change-risk](../rate-change-risk/SKILL.md).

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
