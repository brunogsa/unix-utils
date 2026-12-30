---
words-budget: 1024
---
# Focused baseline and suite inventory (§1.6)

When §1.2 enables repo-green, finish setup (§1.4) and pin each PR's `batch_base_sha` before its first task. Prepare one clean detached [worktree](../../git-worktrees/SKILL.md) with matching dependencies and a shared run directory outside the checkout per base.

Give every consumer both paths. Refresh all three state keys when the base changes.

## What to dispatch

Spawn one fresh-context `agent(subAgent=repo-green-runner, title=Repo-green baseline)` with `mode: baseline`. Supply the planned scope, focused lint and test commands, complete discovery commands and §8.3's full commands for reference.

Start with cheap checks. Use [test impact analysis](https://martinfowler.com/articles/rise-test-impact-analysis.html) to cover affected callers and dependencies. Collect the entire test and lint inventory without executing the full suite. Keep collection diagnostics and distinguish each discovered target from targets actually executed.

Dispatch in the background per §4. Omit the model to use the one specified in the agent file. Set a 30-minute `Monitor` timeout. On expiry call `TaskStop` and follow §5.2.

Use [`/quality-gate shared-validation`](../../quality-gate/SKILL.md) for every command. Preserve the base checkout, receipts, logs and inventory for later focused comparisons. The runner makes no baseline edits.

## Where its report goes

- Save only the runner's **Log path** in `baseline.log_path`.
  - This follows the skill's general "record the path, not the content" convention (see [the batch-end procedure](../SKILL.md)'s verdict-file handling for the same pattern).

- Copy **Failure signatures** verbatim into `baseline.failures`. Each signature pairs a file with a test name or lint rule.
  - §8.3 compares final failures against these signatures to identify failures the batch caused.

- Record the complete **Suite inventory** in `baseline.inventory`. Keep execution status and evidence beside the log. An empty failure list describes only measured targets.

## When skipped

Skip this step when §1.2 disables the repo-green gate. Leave `baseline.log_path`, `baseline.failures` and `baseline.inventory` empty.

Treat a halted or timed-out dispatch the same way. It also leaves all three keys empty.

Without a baseline, the runner cannot identify pre-existing failures. Follow §8.3's entry rules.
