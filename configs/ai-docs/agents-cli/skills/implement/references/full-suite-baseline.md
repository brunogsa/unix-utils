---
words-budget: 1024
---
# Full-suite baseline (§1.6)

Detail for /implement's optional pre-flight baseline capture. Load when §1.2's single repo-green gate choice is on - the same choice that also enables §8.3's batch-end gate.

Run it after worktree setup (§1.4) settles - the tree being measured needs `node_modules` installed, or the baseline measures the wrong tree.

Capture it at each PR's `batch_base_sha` (§3.2), before that PR's first dispatch - once per PR, not once per run.

On a multi-PR run, refresh all three `baseline.*` keys for each later PR the same way.

Why: commits from other sessions can land between PRs, so a baseline taken before the first PR would blame their red on a later PR.

## What to dispatch

Spawn one fresh-context `agent(subAgent=repo-green-runner, title=Repo-green baseline)`, handing it `mode: baseline` plus the repo's full lint + full test commands, repo-wide - the same commands §8.3's gate runs at batch end.

Same dispatch contract as §4: in the background, model omitted so the agent file's own pin applies, capped by a 30-minute `Monitor` timeout, and `TaskStop` plus §5.2's timeout path on expiry.

The runner fixes nothing in `baseline` mode - this run exists only to give §8.3's gate evidence to diff against.

Fixing red here would erase the very signatures that evidence is made of.

## Where its report goes

- Record the runner's **Log path** into the state file's `baseline.log_path` - never the log's content.
  - This follows the skill's general "record the path, not the content" convention (see `batch-end-review.md`'s verdict-file handling for the same pattern).

- Record the runner's **Failure signatures** into `baseline.failures` as returned - short signatures (file + test name, or lint rule + file).
  - This is the set §8.3 diffs its own final failures against to tell pre-existing red from batch-caused red without guessing.

- Record the runner's **Suite inventory** into `baseline.inventory` as returned.
  - The complete set of suite entries (test files, lint targets) this run's commands reported on, whether they passed or failed.
  - This is what §8.3's gate diffs its own inventory against.
  - So an entry added or removed mid-batch reads as unmeasured rather than as a fix or a regression this batch never touched.

## When skipped

When §1.2's repo-green gate choice is off, skip this step entirely - `baseline.log_path`, `baseline.failures`, and `baseline.inventory` stay empty.

A dispatch that halts or times out leaves all three keys empty too, so treat it the same way from there.

Either way §8.3's gate then has nothing to classify against - see its own entry rules for what that costs, since the runner refuses to guess which red is pre-existing.
