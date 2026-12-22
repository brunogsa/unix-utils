# Three-step TDD dispatch

Read this for every RED-GREEN dispatch to subagents, including `implement`, `address-verdicts`, a `quality-gate` harness fix or a `[Harness]` task.

Start each of the three agents with a fresh context for each layer. Assign the work to `tdd-test-writer`, then `tdd-red-verifier`, then `tdd-green-coder`.

An agent that writes both the test and the implementation can mistake an unrelated failure for the expected RED. Separate the three jobs so nobody judges their own work.

## What the caller supplies

- A `Context`/`Units`/`Verification`/`Optional` block covering only the units in the current layer.

- A `run-label` such as `<task-id>-layer<i>`, passed to every step of that layer.

- An optional model override, such as `opus` for a `[Harness]` task. Apply it to all three dispatches. Each agent permits `opus` through `allowedModelOverrides`.

## Layers

The caller groups units by layer and lists the layers innermost first. Work with no layer grouping runs as one layer.

Finish all three steps for every unit of layer 1 before starting any unit of layer 2.

## The three dispatches, one layer at a time

1. **`tdd-test-writer`** - pass the layer's `Context`/`Units`/`Verification`/`Optional` block and the `run-label`.
   - It writes the tests plus empty stubs and commits nothing.

2. **`tdd-red-verifier`** - start a fresh thread. Never reuse the writer’s thread.
   - Pass the same Units, Verification and `run-label`, plus the test and stub paths the writer reported.
   - It runs the tests, judges the failure, saves the raw RED log, and makes the RED commit.

3. **`tdd-green-coder`** - pass the same block for this layer plus the required `red-commit:` and `red-log:`, copied from the verifier's report.
   - If either is missing, the agent returns `blocked`.
   - It writes the implementation only and makes the GREEN commit.

## What the orchestrator checks

As coordinator, only assign work and pass on reports. Never read test output, open the RED log or judge whether the failure was expected.

The verifier makes that judgment. The commit hook enforces it.

- To accept each report, check only that its commit SHA resolves. Check the verifier’s RED commit after step 2 and the coder’s GREEN commit after step 3.

- If the writer or verifier reports `blocked`, follow the caller’s usual steps for a failed task.
  - If the verifier is blocked, assign `tdd-test-writer` again and quote the verifier’s reason. The verifier cannot fix a test.

- Store each step's commit SHA and the RED log path with the caller's evidence so the caller can preserve them later.

- After GREEN, send an independent verifier both commit IDs, the repository path and the RED log path.

  - Have it run [check-green-revert.py](../../../scripts/check-green-revert.py) with `--repo`, `--red`, `--green` and the RED log's test command after `--`.

  - Require the verifier's result and saved log before accepting the layer. A missing result leaves the layer unverified.

  - It checks that the tests pass at GREEN and that undoing GREEN makes an assertion fail.

  - The check fails if the run exceeds `--timeout`, which defaults to 300 s.
    It refuses commands with absolute paths inside the real repo because they would run outside the temporary worktree.

  - If the command exits with a nonzero code, follow the caller’s usual steps for a failed task.
