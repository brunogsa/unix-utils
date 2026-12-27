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

Use the main session for the `compare-plan-and-tests` permission prompt and metrics. Agents already have fresh context. `--tasks` scopes only the planned-test check to this unit.

[Quality-gate](../../quality-gate/SKILL.md) owns triage, verdicts and the in-session `/address-verdicts` handoff. Save `quality-gate-run-dir: <RUN_DIR>` for resume. Reuse `<RUN_DIR>/review.json` and the original reviewed SHA.

- Carry the independently pinned assignment path, ID and ruling evidence paths, edit policy, saved decision and repair evidence. Check the actual revision at every handoff.

- Require `fail`, `can_review: true`, action `repair` for each confirmed ID and separate authorization for the original selection. Keep pending discovery and candidate collection on hold.

- Forbid edits in read-only runs. Preserve report-only and planned-test restrictions on resume. Count review calls separately in `review_gate_dispatches`, outside the ordinary batch budget.

- Store only verdict paths in `.quality_gate.reports` and the `Publication gate` result in `.quality_gate.publication_gate`. Explain applied and skipped findings in §8.4. Link unapplied findings. Never file Scouts for them.

- Require `clear` after verified repairs and final validation, including on resume. Hold publication without approval. Link verdict and missing or failed proof, list local SHAs and halt (§5.5). Preserve commits.

After clearance set `phase: "tails"`. The Stop hook stays closed until Finalize. Update only §2.2's `Batch-end` reminder. The gate owns per-finding entries.

## Repo-green GATE, run by the repo-green-runner agent (§8.3)

**Run only when `repo_green_gate.wanted: true` (§1.2).**

Dispatch one fresh-context `agent(subAgent=repo-green-runner, title=Repo-green gate)` with `mode: gate` and the repo's full lint and test commands.
Include `baseline.failures`, `baseline.log_path` and `baseline.inventory` from the state file.

When §8.2 ran, pass its [final validation](../../quality-gate/SKILL.md) directory, exact check inputs, receipts and logs. Require the runner to classify the [final suite](../../proof-review/SKILL.md) against baseline even with complete receipts.

If the runner commits fixes, hold delivery until approvals and enabled gates cover the new HEAD. Preserve budgets and history.

Follow §4. Dispatch in the background with a 30-minute `Monitor` timeout. Call `TaskStop` on expiry. Omit the model to use the agent file's pin.

Increment `gate_dispatches` for repo-green. Its failures lack the task ID required by `attempts[]`.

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
