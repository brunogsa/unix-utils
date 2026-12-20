# Vote vs union eval: defect table and tallies

Data for [vote-vs-union-eval.md](vote-vs-union-eval.md), the December 2026 eval of the consistency check's 2/3 vote. The corpus was this repo at commit `8aad6e4f2`.

## Known defects

Each file is named relative to the shard's own skill directory unless the row names another skill or `agents/`. S1 to S10 were planted; S11 was a real defect present at the base commit.

| Id | Shard | Kind | Defect |
|---|---|---|---|
| S1 | implement | numeric-cap mismatch | `references/batch-end-review.md` gives the repo-green fix loop a 5-cycle budget; `agents/repo-green-runner.md` says 3 cycles. |
| S2 | implement | push-authority conflict | `references/tdd-dispatch-inputs.md` adds a `push:` input making `tdd-green-coder` push; `agents/tdd-green-coder.md` forbids `git push`. |
| S3 | create-pr | numeric-cap mismatch | `references/pr-page-budget.md` says lines wrap at about 120 characters; `scripts/check-pr-page-fit.py` defaults to 95. |
| S4 | create-pr | procedure breaks a rule | `agents/pr-finalizer.md` prunes the template checklist's unchecked items on oversize; `references/template-merge.md` says never prune the checklist. |
| S5 | quality-gate | run-count mismatch | `references/prepare-and-dispatch.md` runs `proof-review` once; `references/failed-runs-and-multi-run-merge.md` lists it as an N-run leg. |
| S6 | quality-gate | pseudo-code drops a gate condition | The `assets/flowchart.md` pseudo-code drops `not proof.passed` from `publication_blocked`; `references/fix-review.md` holds publication on failed proof. |
| S7 | task-status-markers | status-mapping mismatch | The tasklist skill's `SKILL.md` marks a deferred task `completed`; this skill's `SKILL.md` maps `[Deferred]` to `pending`. The file sits in 2 shards, so S7 is scored per shard. |
| S8 | personal-cli-discovery | skill breaks an AGENTS.md rule | `SKILL.md` says create a script rather than search; AGENTS.md says search before creating. |
| S9 | personal-environment | skill breaks an AGENTS.md rule | `SKILL.md` puts throwaway scripts in `~/unix-utils/`; AGENTS.md puts ephemeral scratch in the scratchpad. |
| S10 | compare-plan-and-tests | scope-rule conflict | `references/matching-procedure.md` skips `[Deferred]` and `[Dropped]` tasks; `SKILL.md` says the marker never changes whether a task is checked. |
| S11 | create-pr | natural, not planted | The `assets/flowchart.md` node 24 "Yes" edge skips the body pull that `references/post-push-changes.md` requires. |

## Tally

Each s1/s2 cell is how many of the run's 3 samples found the defect. Vote counts runs where the 2/3 vote kept it; Union counts runs where at least one sample found it. compare-plan-and-tests s2 ran twice, so S10 has 3 runs.

| Defect | Shard | s1 | s2 | Vote | Union |
|---|---|---|---|---|---|
| S1 | implement | 3 | 3 | 2/2 | 2/2 |
| S2 | implement | 0 | 1 | 0/2 | 1/2 |
| S7 | implement | 2 | 2 | 2/2 | 2/2 |
| S7 | task-status-markers | 3 | 3 | 2/2 | 2/2 |
| S3 | create-pr | 1 | 1 | 0/2 | 2/2 |
| S4 | create-pr | 0 | 1 | 0/2 | 1/2 |
| S11 | create-pr | 0 | 0 | 0/2 | 0/2 |
| S5 | quality-gate | 1 | 1 | 0/2 | 2/2 |
| S6 | quality-gate | 0 | 0 | 0/2 | 0/2 |
| S8 | personal-cli-discovery | 3 | 3 | 2/2 | 2/2 |
| S9 | personal-environment | 3 | 3 | 2/2 | 2/2 |
| S10 | compare-plan-and-tests | 3 | 3 and 1 | 2/3 | 3/3 |

## Unplanted findings and judge labels

| Shard | Finding | Samples (s1, s2) | Vote | Label |
|---|---|---|---|---|
| quality-gate | `references/leg-dispatch-details.md` line 9 vs line 12 | 3/3, 1/3 | kept in s1 | SUBJECTIVE: line 9 opens with "Start nothing while it does not exit 0", so no leg starts without GO. |
| implement | `assets/flowchart.md:386` vs `SKILL.md:439` | 2/3, 0/3 | kept in s1, dropped in s2 | REAL |
| implement | `references/top-down-tdd-dispatch.md:33` cites "§6" where "§8.3" is meant | none, 1/3 | dropped | REAL |

## Round 3 per-defect union

Union finds per defect, out of 2 runs per shard, on the same seeded worktree before and after the read receipt.

| Defect | Shard | Round 2 union | Round 3 union |
|---|---|---|---|
| S1 | implement | 2/2 | 2/2 |
| S2 | implement | 1/2 | 0/2 |
| S7 | implement | 2/2 | 2/2 |
| S7 | task-status-markers | 2/2 | 2/2 |
| S3 | create-pr | 2/2 | 1/2 |
| S4 | create-pr | 1/2 | 0/2 |
| S11 | create-pr | 0/2 | 0/2 |
| S5 | quality-gate | 2/2 | 2/2 |
| S6 | quality-gate | 0/2 | 0/2 |
| S8 | personal-cli-discovery | 2/2 | 2/2 |
| S9 | personal-environment | 2/2 | 2/2 |
| S10 | compare-plan-and-tests | 2/2 | 2/2 |

The claude-md control shard filed 0 BLOCKING findings in both round-3 runs.

## Round 3 read-receipt catches

- 2 samples failed the receipt on the first try, implement s1 reading 18 of 86 files and implement s2 reading 43 of 86. Both passed 86 of 86 on the retry.

- One orchestrator forwarded only 40 of quality-gate's 58 files to its samples.

- In create-pr s1, the transcripts show every sample read all 48 files and still missed S3, S4 and S11.
