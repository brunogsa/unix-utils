# Three-step TDD dispatch

Read this when you dispatch RED-GREEN work to subagents, whoever the caller is (`implement`, `address-verdicts`, a `quality-gate` harness fix, a `[Harness]` task). The chain is three fresh contexts per layer: `tdd-test-writer`, then `tdd-red-verifier`, then `tdd-green-coder`.

Why three contexts: one agent writing a test, judging its RED, and writing the code is the agent most likely to accept a wrong RED. The chain splits those three jobs so each judge never reviews its own work.

## What the caller supplies

- A layer's `Context`/`Units`/`Verification`/`Optional` block, scoped to that layer's units.

- A `run-label` such as `<task-id>-layer<i>`, passed to every step of that layer.

- Optionally a model override, such as `opus` for a `[Harness]` task. It goes to all three dispatches, not only the last. Each of the three agents allows `opus` through `allowedModelOverrides`.

## Layers

The caller groups units by layer and lists the layers innermost first. Work with no layer grouping runs as one layer.

Run the layers breadth-first: every unit of layer 1 goes through all three steps before any unit of layer 2 starts. Innermost-first (bottom-up) is the default order. Top-down mode reorders the layers outside-in and keeps its own file in the `implement` skill.

## The three dispatches, one layer at a time

1. **`tdd-test-writer`** - pass the layer's `Context`/`Units`/`Verification`/`Optional` block and the `run-label`.
   - It writes the tests plus empty stubs and commits nothing.

2. **`tdd-red-verifier`** - a fresh dispatch, never the writer's thread.
   - Pass the same Units, Verification and `run-label`, plus the test and stub paths the writer reported.
   - It runs the tests, judges the failure, saves the raw RED log, and makes the RED commit.

3. **`tdd-green-coder`** - pass the same block for this layer plus the required `red-commit:` and `red-log:`, copied from the verifier's report.
   - A dispatch missing either comes back `blocked`.
   - It writes the implementation only and makes the GREEN commit.

## What the orchestrator checks

The orchestrator only dispatches and relays. It never reads test output, never opens the RED log, and never judges whether a failure is the intended one - the verifier owns that judgment and the commit hook enforces it.

- Accept each report by resolving its commit SHA and nothing else: the verifier's RED commit after step 2, the coder's GREEN commit after step 3.

- Route a `blocked` writer or verifier report to the caller's failure path, like any task failure.
  - A verifier block re-dispatches `tdd-test-writer` with the verifier's quoted reason, because the verifier cannot fix a test.

- Record each step's commit SHA and the RED log path where the caller keeps evidence, so the later evidence preservation finds them.

- After each GREEN commit, the verifier step runs `scripts/check-green-revert.py` with `--repo`, `--red`, `--green` and the RED log's test command.

  - It proves the tests pass at GREEN and fail by assertion with GREEN reverted.

  - It fails a run that outruns `--timeout` (default 300 s) and refuses a command naming an absolute path inside the real repo, since that command would run outside the throwaway worktree.

  - A non-zero exit goes to the caller's failure path like any task failure.
