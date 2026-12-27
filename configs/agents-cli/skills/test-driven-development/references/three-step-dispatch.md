# Three-step TDD dispatch

Read this for every RED-GREEN dispatch to subagents, including `implement`, `address-verdicts`, a `quality-gate` harness fix or a `[Harness]` task.

## One team per task

Apply the [session budget](../../dispatch-and-verify-agents/SKILL.md). Start each role fresh once per task. Keep three distinct IDs keyed by task and role. Reuse only the matching thread across layers, chunks and retries.

In Claude Code use `Agent` then `SendMessage` to the returned ID. In Codex use `spawn_agent` with `fork_turns="none"` then `followup_task`. Use the client's equivalent where available. Verify the recipient's role before each handoff.

After each step, report task, checkout, HEAD, owner and role IDs, label, chunk, layer, attempt, SHAs and proof paths to the root. On resume, reconcile these against the checklist, log hashes and history before advancing.

Stop the previous worker before replacing only a missing role in fresh context. Pass verified inputs for the first unfinished step. Hold on uncertain ownership, state or proof. Never repeat a verified commit.

## What the caller supplies

- A `Context`/`Units`/`Verification`/`Optional` block covering only the units in the current layer.

- Reuse the task's globally unique `run-label` except for [rejected RED recovery](#rejected-red-recovery). Check both files are unused before assigning a fresh label.

- Pass chunk, layer and attempt separately. Use a new absolute log path per capture and reversal. Preserve old logs and append evidence.

- An optional model override, such as `opus` for a `[Harness]` task. Apply it to all three dispatches. Each agent permits `opus` through `allowedModelOverrides`.

## Layers

The caller groups units by layer and lists the layers innermost first. Work with no layer grouping runs as one layer.

Finish RED, GREEN and reversal before advancing. Verify the prior SHAs and saved reversal verdict against this task and attempt. Route new behavior back through the writer.

## The three roles, one layer at a time

1. **`tdd-test-writer`** - pass the layer's `Context`/`Units`/`Verification`/`Optional` block and the `run-label`.
   - It writes the tests plus empty stubs and commits nothing.

2. **`tdd-red-verifier`** judges RED independently of both authors.
   - Pass the same Units, Verification and `run-label`, plus the test and stub paths the writer reported.
   - It runs the tests, judges the failure, saves the raw RED log, and makes the RED commit.

3. **`tdd-green-coder`** - pass the same block for this layer with the current `run-label` and required `red-commit:` and `red-log:`, copied from the verifier's report.
   - If either is missing, the agent returns `blocked`.
   - It writes the implementation only and makes the GREEN commit.

## What the orchestrator checks

As coordinator, only assign work and pass on reports. Never read test output, open the RED log or judge whether the failure was expected.

The verifier makes that judgment. The commit hook enforces it.

- To accept each report, check only that its commit SHA resolves. Check the verifier’s RED commit after step 2 and the coder’s GREEN commit after step 3.

- If the writer or verifier reports `blocked`, follow the caller’s usual steps for a failed task.
  - Before an authorized writer retry, quote the verifier's reason and check [rejected RED recovery](#rejected-red-recovery). The verifier cannot fix a test.

- Save the [RED report](../../../agents/tdd-red-verifier.md#report-format) and both SHAs with the root. Pin the matching entry by evidence path, header and stamp. Preserve the exact command, raw log path and digest.

- After GREEN or on resume, send the same verifier a reversal request. Include repository, test and stub paths, both SHAs and the saved RED report. A replacement needs the same inputs.

  - Verify the entry, command, stamp, log hash and RED commit agree.

  - Run [check-green-revert.py](../../../scripts/check-green-revert.py) with `--repo`, `--red`, `--green` and the recorded command as one argument after `--`.

  - Require the verifier's result and saved log before accepting the layer. Hold missing or mismatched evidence.

  - It checks that the tests pass at GREEN and that undoing GREEN makes an assertion fail.

  - The check fails if the run exceeds `--timeout`, which defaults to 300 s.
    It refuses commands with absolute paths inside the real repo because they would run outside the temporary worktree.

  - If the command exits with a nonzero code, follow the caller’s usual steps for a failed task.

## Rejected RED recovery

When a rejected RED capture persists in the open attempt, the [hook](../../../hooks/lib/tdd_commit_evidence/evidence_entries.py) checks it alongside the next RED. A passing RED would still block the corrected commit.

Keep the task, owner, writer, attempt history and limits. Before an authorized retry, preserve the rejected entry, raw log, reason, prior checklist and verification history. Record the old and new labels together under the same task.

Stop only the verifier and coder bound to the old label. Confirm release before replacing each in fresh context on first use. Give all three roles the new unique label. Have the writer correct the tests and the verifier recapture RED before GREEN. Keep this label thereafter.
