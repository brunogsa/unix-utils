# Verify a requested worktree rehearsal

From the clean candidate root, run the [worktree scenarios](../scripts/tests/rehearse-worktrees.test.py) and both regression suites with the [repository runner](../../../run-tests.py). Use one pytest process to collect evidence for an independent observer. Keep the default worker budget for ordinary test runs.

```sh
tests=configs/agents-cli/skills/implement/scripts/tests
./configs/agents-cli/run-tests.py "$tests/rehearse-worktrees.test.py" \
  "$tests/rehearsal_inventory.test.py" "$tests/rehearsal_capacity.test.py" \
  -- -o addopts= --import-mode=importlib -p no:cacheprovider
```

For an observed run, set `WORKTREE_REHEARSAL` to a JSON object before starting the runner. Supply the absolute path of the clean candidate as `checkout` and its full Git commit ID as `commit`. Choose a unique `run` using letters, digits, underscores or hyphens. Set `output` to a new absolute directory outside the candidate under a private parent.

Keep the runner log, exit status and each JSON file under `output`. Check each file's `run`, `checkout` and `commit` against the requested values before comparing its `observed` data. Finish independent checks after failures. Hold dependent writes and release if any required evidence fails or is missing.

The scenarios [isolate disposable repositories](../scripts/rehearsal_fixture.py), [record a worker run](../scripts/rehearsal_capture.py) and [simulate publication](../scripts/rehearsal_publication.py). They [run tasks serially and in parallel](../scripts/rehearsal_runs.py) and [compare the results](../scripts/rehearsal_comparison.py).

They also check [cleanup and recovery](../scripts/rehearsal_cleanup.py), [test collection and file isolation across checkouts](../scripts/rehearsal_inventory.py) and [worker capacity limits](../scripts/rehearsal_capacity.py).

To check two local JSON files, run [`python3 configs/agents-cli/skills/implement/scripts/check-worktree-rehearsal.py EXPECTED OBSERVED`](../scripts/check-worktree-rehearsal.py) from the repository root. It compares expectations pinned to a commit with observations of [worker execution](../scripts/rehearsal_worker.py), [skill discovery](../scripts/rehearsal_discovery.py) and [PR dependencies](../scripts/rehearsal_delivery.py). A match grants no authority to release or dispatch work.
