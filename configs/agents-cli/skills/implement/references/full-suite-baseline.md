---
words-budget: 1024
---
# Full-suite baseline (§1.6)

Load this when §1.2 enables the repo-green gate. That choice enables both pre-flight baseline capture and §8.3's batch-end gate.

Wait for worktree setup (§1.4) to finish. The baseline must measure the checkout with `node_modules` installed.

Capture a baseline at each PR's `batch_base_sha` (§3.2) before dispatching its first task.

On a multi-PR run, refresh all three `baseline.*` keys for each later PR the same way.

Other sessions can commit between PRs. Reusing the first PR's baseline could wrongly blame a later PR for failures those sessions introduced.

## What to dispatch

Spawn one fresh-context `agent(subAgent=repo-green-runner, title=Repo-green baseline)` with `mode: baseline`. Supply the same repo-wide lint and test commands as §8.3.

Dispatch in the background per §4. Omit the model to use the one specified in the agent file. Set a 30-minute `Monitor` timeout. On expiry call `TaskStop` and follow §5.2.

The runner makes no fixes in `baseline` mode. A fix would erase the failure signatures §8.3 needs for comparison.

## Where its report goes

- Save only the runner's **Log path** in `baseline.log_path`.
  - This follows the skill's general "record the path, not the content" convention (see [the batch-end procedure](../SKILL.md)'s verdict-file handling for the same pattern).

- Copy **Failure signatures** verbatim into `baseline.failures`. Each signature pairs a file with a test name or lint rule.
  - §8.3 compares final failures against these signatures to identify failures the batch caused.

- Record the runner's **Suite inventory** into `baseline.inventory` as returned.
  - Include every test file and lint target the commands reported, whether it passed or failed.
  - §8.3 compares inventories to classify entries added or removed during the batch as unmeasured. Counting them as fixes or regressions would misstate the result.

## When skipped

Skip this step when §1.2 disables the repo-green gate. Leave `baseline.log_path`, `baseline.failures` and `baseline.inventory` empty.

Treat a halted or timed-out dispatch the same way. It also leaves all three keys empty.

Without a baseline, the runner cannot identify pre-existing failures. Follow §8.3's entry rules.
