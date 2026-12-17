# Per-layer TDD dispatch

Read this at §4.0 only for a task whose plan entry sets `tdd-mode: per-layer`. Every other tdd-green-coder-lane task keeps the single `tdd-green-coder` dispatch of §4.1.

## When the mode applies

- The plan sets `tdd-mode: per-layer` on the task, or `tdd-mode: top-down` in its header.
  - Top-down runs every layer here, ordered per [`top-down-tdd-dispatch.md`](top-down-tdd-dispatch.md). With the field absent, the task runs the default single-dispatch flow.

- The task's units are grouped by layer in the plan, listed in the order the layers run.

Why a separate mode: one agent writing a test, judging its RED, and writing the code is the agent most likely to accept a wrong RED. Per-layer splits those three jobs across three contexts.

## The three dispatches, one layer at a time

Run the layers breadth-first: every unit of layer 1 goes through all three steps before any unit of layer 2 starts. Each dispatch follows §4.0's background, `Monitor`-cap and model-omitted contract.

1. **`tdd-test-writer`** - pass the layer's `Context`/`Units`/`Verification`/`Optional` block, built as §4.1 builds it, scoped to this layer's units, with `<run-label>` set to `<task-N>-layer<i>`.
   - It writes the tests plus empty stubs and commits nothing.

2. **`tdd-red-verifier`** - a fresh dispatch, never the writer's thread.
   - Pass the same Units, Verification and `run-label`, plus the test and stub paths the writer reported.
   - It runs the tests, judges the failure, saves the raw RED log, and makes the RED commit.

3. **`tdd-green-coder` with `mode: per-layer`** - pass the §4.1 block for this layer plus `red-commit:` and `red-log:` copied from the verifier's report.
   - It writes the implementation only and makes the GREEN commit.

## What the orchestrator checks

The orchestrator only dispatches and relays. It never reads test output, never opens the RED log, and never judges whether a failure is the intended one - the verifier owns that judgment and the commit hook enforces it.

- Accept each report through §5.1's SHA-resolve check alone: the verifier's RED commit after step 2, the coder's GREEN commit after step 3.
- A `blocked` writer or verifier report goes to §5.2 like any task failure.
  - A verifier block re-dispatches `tdd-test-writer` with the verifier's quoted reason, because the verifier cannot fix a test.

- Record each step's commit SHA and the RED log path in the task's state-file attempt, so §4.4's evidence preservation finds them.

- After each GREEN commit, the verifier step runs `scripts/check-green-revert.py` with `--repo`, `--red`, `--green` and the RED log's test command.
  - It proves the tests pass at GREEN and fail by assertion with GREEN reverted.
  - It fails a run that outruns `--timeout` (default 300 s) and refuses a command naming an absolute path inside the real repo, since that command would run outside the throwaway worktree.
  - A non-zero exit goes to §5.2 like any task failure.
