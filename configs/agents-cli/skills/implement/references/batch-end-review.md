# Optional batch gates

Read only the gates enabled in §1.2. Run them after the leak check and before the review package, including during [pending publication](failure-and-halt.md#pending-publication).

## Gate each PR

Process one branch for ordinary units, including direct delivery. For [task stacks](stacked-by-task-batch-end.md), check out each task branch bottom-up. Use the unit base for the first PR and the verified parent tip for each child. Scope planned tests to that PR's tasks.

Save the ordered targets in the session scratchpad. Include each checkout, base and head branches, base SHA, reviewed and final HEAD, task IDs, run directory, baseline, approvals and gate results. Restore only matching results into active fields. Clear stale fields before switching targets. Resume matching runs without redispatch. Keep earlier decisions and budgets.

If a parent moves, restack descendants onto the verified parent before gating them. Refresh [§1.6's baseline](full-suite-baseline.md) for a changed base when enabled. Recheck changed scopes and approvals at their actual revisions. Before opening each PR restore its own evidence and verify its base and head still match.

After a [split](forced-refactor-split.md), replace the original target with the refactor branch on its original base, then the behavior branch on the verified refactor tip. Apply §8.2 and §8.3 as enabled to each new checkout. Use the updated plan's task scope per branch. With no assigned tasks pass `--plan none` and omit `--tasks`. Never split these outputs again.

Persist the replacement order once before gating the new heads. Retain matching results for unchanged parents. Use that same list through [reconciliation](forced-refactor-split.md#reconcile-final-targets), [publication and registration](stacked-by-task-batch-end.md), including on resume.

## The quality-gate tail (§8.2)

**Run only when `quality_gate.wanted: true` (§1.2).**

Run one [quality gate](../../quality-gate/SKILL.md) per PR before §8.3. Resume the saved run after interruptions. Verify repairs with focused checks. Include tests from `compare-plan-and-tests` in final validation.

[Rate the branch](batch-end-pr.md#rate-the-tier-first) before invoking the gate, even without a planned PR. Supply the file only on success. On failure omit `--risk-tier-file` and give the coordinator `Unknown` and the cause for this run.

Always pass `--auto` to prevent setup prompts. Add `--report-only` when §1.2's auto-fix answer was no.

Invoke the skill in this session with the paths §1.1 resolved. Pass `--spec none` if §1.1 found no spec.

```text
/quality-gate --spec <spec|none> --plan <plan> --tasks <this PR's task-ids>
              --base-ref <PR_BASE_SHA> [--risk-tier-file risk-tier_<branch-slug>.md]
              --auto [--report-only]
```

Pass `--base-ref` to prevent a review against `origin/HEAD` that includes unrelated changes.

Use the main session for the `compare-plan-and-tests` permission prompt and metrics. Agents already have fresh context. `--tasks` scopes only the planned-test check to this PR.

[Quality-gate](../../quality-gate/SKILL.md) owns triage, verdicts and the in-session `/address-verdicts` handoff. Save `quality-gate-run-dir: <RUN_DIR>` for resume. Reuse `<RUN_DIR>/review.json` and the original reviewed SHA.

- Carry the independently pinned assignment path, ID and ruling evidence paths, edit policy, saved decision and repair evidence. Check the actual revision at every handoff.

- Require `fail`, `can_review: true`, action `repair` for each confirmed ID and separate authorization for the original selection. Keep pending discovery and candidate collection on hold.

- Forbid edits in read-only runs. Preserve report-only and planned-test restrictions on resume. Count review calls separately in `review_gate_dispatches`, outside the ordinary batch budget.

- Store verdict paths in `.quality_gate.reports` and the exact `Publication gate` result in `.quality_gate.publication_gate`. Restore them together. Explain applied and skipped findings in §8.4. Link unapplied findings. Never file Scouts for them.

- Require `clear` after verified repairs and final validation, including on resume. Hold publication without approval. Link verdict and missing or failed proof and list local SHAs. Preserve commits.

  Whenever §8.3 is enabled, continue under hold for classification and repairs after completed full-command failures, even without a PR. Pass the base, final HEAD, operation and original receipts. Halt (§5.5) on other holds.

After clearance, update only §2.2's `Batch-end` reminder. The gate owns per-finding entries.

## Repo-green GATE, run by the repo-green-runner agent (§8.3)

**Run only when `repo_green_gate.wanted: true` (§1.2).**

Dispatch one fresh-context `agent(subAgent=repo-green-runner, title=Repo-green gate)` with `mode: gate` and the repo's full lint and test commands.
Include `baseline.failures`, `baseline.log_path` and `baseline.inventory` from the state file.

Run cheap checks first. Once otherwise ready, obtain one passing full lint and test run per eligible PR or milestone. Share [`/quality-gate shared-validation`](../../quality-gate/SKILL.md) inputs, run directory, receipts and logs across both gates and delivery. The coordinator runs missing commands even without §8.2.

Give the runner §1.6's shared checkout, run directory and execution records. Preserve completed failures for comparison. Refresh affected checks on changed inputs. A new HEAD invalidates prior final receipts.

On a repair handoff, hold publication. Preserve history, gate dispatches and attempts per signature. Independently recheck the fixes and their effects with fresh reviewers and focused tests. Resume §8.2 when enabled. Require fresh approvals before the next full run, then return its evidence to a fresh runner.

Follow §4. Dispatch in the background with a 30-minute `Monitor` timeout. Call `TaskStop` on expiry. Omit the model to use the agent file's pin.

Increment `gate_dispatches` for repo-green. Its failures lack the task ID required by `attempts[]`.

`~/.claude/agents/repo-green-runner.md` defines failure classification and the three-cycle fix budget per failure. The runner reports pre-existing failures without fixing them.

Never fix a failure the runner returns.

**The gate requires §1.6's baseline.** §1.2 enables or disables both together. Check for missing baseline data even when enabled.
Check all three keys and the underlying records. A timed-out runner can leave an empty inventory.

**Return the evidence to enabled §8.2.** Require the runner's written comparison, including inventories and failure lines, for every failed command. Halt on an unclassifiable result, missing evidence or incomplete execution.

- On `GREEN`, resume held §8.2 validation and refresh it after any repairs.
- On `GREEN-WITH-EXCEPTIONS`, require enabled §8.2. Resume the saved `/quality-gate` run with current evidence for its [draft PR decision](../../quality-gate/SKILL.md). Include both lists in the report.

- `HALT` stops the affected unit per [`failure-and-halt.md`](failure-and-halt.md) §5.5. Name every remaining failure. Only the human can clear this halt.

When §8.2 is enabled, hold publication until it explicitly clears the operation. A runner verdict alone grants no publication authority. Halt (§5.5) on missing clearance.

Then call `implement-loop-state.py --budget <state-file>`. Halt at §5.5 on `exhausted: true` unless the verdict is `GREEN` or `GREEN-WITH-EXCEPTIONS`.

This budget covers the entire run. The runner must also meet its three-cycle limit per signature.
