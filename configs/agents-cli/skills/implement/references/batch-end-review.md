# Optional batch gates

Read only the gates enabled in §1.2. Run them after the leak check and before the review package, including during [pending publication](failure-and-halt.md#pending-publication).

## The quality-gate tail (§8.2)

**Run only when `quality_gate.wanted: true` (§1.2).**

Run this before §8.3 so the repo-green gate includes any tests `compare-plan-and-tests` writes.

[Rate the branch](batch-end-pr.md#rate-the-tier-first) before invoking the gate, even without a planned PR. The gate needs the shared rating file.

Always pass `--auto` to prevent setup prompts. Add `--report-only` when §1.2's auto-fix answer was no.

Invoke the skill in this session with the paths §1.1 resolved. Pass `--spec none` if §1.1 found no spec.

```text
/quality-gate --spec <spec|none> --plan <plan> --tasks <this unit's task-ids>
              --base-ref <BATCH_BASE_SHA> --risk-tier-file risk-tier_<branch-slug>.md
              --auto [--report-only]
```

Pass `--base-ref` to prevent a review against `origin/HEAD` that includes unrelated changes.

Run the skill in the main session for two reasons.

- Only the main session displays the `compare-plan-and-tests` write-permission prompt.
- Review agents already use fresh context and metrics run in the main session. An extra dispatch would add a nesting level.

`--tasks` limits only the planned-test check to this unit's task IDs. This keeps PR-2's review from flagging tests due in PR-3.

Quality-gate handles verdict files, triage, the `/address-verdicts` handoff and the closing report.

Process the result as follows.

- Record each verdict file **path** into `.quality_gate.reports`, never its content.
- Include the closing report in §8.4's package. Identify applied and skipped findings and explain why.
- Save its `Publication gate` result to `.quality_gate.publication_gate` before advancing.

  For `held` or a missing result, record the reports and halt at §5.5. Link the failed verification or missing proof and the verdict.
  List local commit SHAs and leave the commits in place. Repo-green cannot clear this hold.
- Never create a `[Scout]` for an unapplied finding. The package links its verdict file.
  - The human reviews the file directly. Creating a `[Scout]` per finding once produced 85 duplicate tasklist entries in an 11-PR series.

After the tail completes and the publication gate clears, set `phase: "tails"`. The Stop hook blocks on `tails` until Finalize.

Update only the `Batch-end` reminder §2.2 created when `quality_gate.wanted` was true. `/quality-gate` creates its own per-finding entries. Never duplicate them.

## Repo-green GATE, run by the repo-green-runner agent (§8.3)

**Run only when `repo_green_gate.wanted: true` (§1.2).**

Dispatch one fresh-context `agent(subAgent=repo-green-runner, title=Repo-green gate)` with `mode: gate` and the repo's full lint and test commands.
Include `baseline.failures`, `baseline.log_path` and `baseline.inventory` from the state file.

Follow §4. Dispatch in the background with a 30-minute `Monitor` timeout. Call `TaskStop` on expiry. Omit the model to use the agent file's pin.

Increment `gate_dispatches` only. Each `attempts[]` entry requires a task ID, which repo-green failures lack.

`~/.claude/agents/repo-green-runner.md` defines failure classification and the three-cycle fix budget per failure. The runner reports pre-existing failures without fixing them.

Never fix a failure the runner returns.

**The gate requires §1.6's baseline.** §1.2 enables or disables both together. Check for missing baseline data even when enabled.
A halted or timed-out baseline dispatch can leave both keys empty.

**Follow the runner's verdict.**

- `GREEN` proceeds to Finalize (§8.4).
- `GREEN-WITH-EXCEPTIONS` proceeds to §8.4. Include both Scout and Unclassifiable lists so the package identifies every unfixed or unclassified failure.

- `HALT` stops the run per [`failure-and-halt.md`](failure-and-halt.md) §5.5. Name every remaining failure. Only the human can clear this halt.

Then call `implement-loop-state.py --budget <state-file>`. Halt at §5.5 on `exhausted: true` unless the verdict is `GREEN` or `GREEN-WITH-EXCEPTIONS`.

This budget covers the entire run. The runner must also meet its three-cycle limit per signature.
