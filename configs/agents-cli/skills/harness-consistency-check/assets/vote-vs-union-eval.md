---
words-budget: 2048
---

# Experiment: 2/3 majority vote vs union of samples in the consistency check

## Executive summary

This record explains, with method and numbers, why the consistency check dropped its 2/3 majority vote. The check audits the harness's skills and instruction files for contradicting rules. 3 independent AI agents, called samples, read each group of files, called a shard. The check kept a finding only if at least 2 samples filed it, to filter out subjective findings.

To test that vote, we planted contradictions in an isolated copy of the repo and ran the check on it. The vote found 48% of them and filtered out no subjective findings, while the union, every finding any sample filed, found 76%. So the check now keeps the union, and in unattended runs one fresh AI judge, not a human, rules on each finding.

The 3 samples of a shard got one skill's file list, but each read a different subset, often skipping one side of a contradiction. So agreement measured read overlap, not truth. A third round made each sample list every file it read in full, and this read receipt caught 3 partial reads.

Yet the union found no more defects: 15 of 24 chances to find a planted defect, against 18 before, and samples that read every file still missed 4 planted defects. Full reads fix coverage, not detection. Still open: the receipt is self-reported, and checking it against the files each sample actually opened would make it tamper-proof, but only in Claude Code.

## Glossary

- **BLOCKING:** the severity a sample gives a finding that must be fixed. Only BLOCKING findings were scored; lower-severity ADVISORY findings were not.

- **Control shard:** `claude-md`, which got no planted defect, so any BLOCKING finding there counted as a false finding.

- **FALSE:** the judge's label for a finding whose quotes do not support its claim, or fail `verify-quote.py`.

- **Orchestrator:** a `consistency-shard-orchestrator` run. It dispatches 3 samples on one shard and merges their reports.

- **Planted defect (S1 to S10):** a contradiction edited into the eval copy on purpose, with an answer key kept outside the copy. S11 was a real defect already in the repo.

- **Read receipt:** one `[READ] <path>` line per file a sample read in full. `check-read-receipt.py` compares those lines with the shard's file list and reports any file missing.

- **REAL:** the judge's label for a finding whose verbatim quotes contradict each other or break a written rule.

- **Recall:** the share of chances in which the defect was found.

- **Run chance:** one planted defect in one orchestrator run that could have found it. Each shard ran twice (s1 and s2), so a defect counts 2 chances.

- **Sample (child):** one `consistency-ensemble-child` run, which reads the shard and files its findings independently of the other 2.

- **Sample chance:** one planted defect in one sample that could have found it, so 3 per run.

- **Shard:** one slice of the repo the consistency check audits on its own, usually one skill's files plus AGENTS.md.

- **SUBJECTIVE:** the judge's label for a finding that states a preference with no verifiable contradiction.

- **Union:** keep a finding if any of a run's 3 samples filed it.

- **`verify-quote.py`:** the script that checks a finding's quotes appear word for word in the cited files.

- **Vote:** keep a finding only if at least 2 of a run's 3 samples filed it.

## Question and decision rule

The eval ran in December 2026. It asked: does the 2/3 majority vote in `consistency-shard-orchestrator` lower subjective and false BLOCKING findings enough to pay for 3 `consistency-ensemble-child` samples per shard?

Hypothesis: we expected the vote to cut SUBJECTIVE and FALSE findings, because 2 independent samples rarely file the same weak finding.

Decision rule, fixed before any run. Keep the vote only if both hold:

- the vote's SUBJECTIVE+FALSE share is at least 15 points lower than a single sample's;

- the vote keeps at least 90% of the distinct REAL findings that either arm found.

A loss or an inconclusive result drops the vote, since it costs 3 samples per shard and must clearly earn them.

## Method

**Corpus.** All runs read this repo at commit `8aad6e4f2` in isolated worktrees, since parallel sessions were editing the live tree.

**Shards.** 8 shards were picked:

- `claude-md` (the AGENTS.md shard);

- the 3 largest skills by prose: `implement`, `create-pr`, `quality-gate`;

- 4 picked at random with `random.seed(35)`: `task-status-markers`, `personal-cli-discovery`, `compare-plan-and-tests`, `personal-environment`.

Deviation: `usage-audit` was the largest shard by words (244,116), but 177 of its 249 files are `usage-history` JSON data. It was skipped as unrepresentative.

**Arms.** Vote is each orchestrator run's 2/3 vote over its 3 samples. Single sample is each raw sample report taken alone. Union, derived from the same runs, counts a finding if any of a run's 3 samples filed it.

**Judge.** A blinded opus `reviewer` labels the pooled, deduplicated BLOCKING findings per shard, never seeing which arm produced each. `verify-quote.py` runs first; a finding whose quote fails it is FALSE without judgment.

**Round 1: natural defects (superseded).** 8 voted runs, 24 samples, on the unmodified corpus. It found 1 defect, and one finding cannot decide the rule; reaching about 10 REAL findings by plain reruns would have taken about 240 samples. So round 2 replaced it.

**Round 2: seeded defects.** A second detached worktree at `8aad6e4f2` received 10 planted BLOCKING-grade cross-file contradictions (S1 to S10). The round-1 defect was still present at that commit, so it counted as an 11th known defect (S11). The answer key lived outside the worktree so no sample could read it.

Each sample was told to read every file of its shard in full and list them; a sample that skipped a file had its report marked INCOMPLETE. Each shard got 2 orchestrator runs (s1 and s2), 16 runs in all. claude-md got no plant, since its shard lists only AGENTS.md, which no plant could edit.

**Round 3: read receipt.** Same seeded worktree, re-run after commits `6ec6bf258` (`check-read-receipt.py`) and `5ff37c2c7` (each sample ends its report with one `[READ]` line per file read in full; the orchestrator re-dispatches a sample once with its missing files). 16 orchestrator runs, s1 and s2 per shard, union arm only.

## Results

Round 1: 1 of 24 samples filed a BLOCKING finding, the REAL defect S11. The vote dropped it at 1 of 3 votes, because samples 2 and 3 never read the file holding it. Every digest reported partial reads; no claude-md sample read AGENTS.md in full.

Round 2 recall over the 11 known defects:

| Measure | Single sample | Vote | Union | Rule threshold |
|---|---|---|---|---|
| Recall | 55% (41 of 75 sample chances) | 48% (12 of 25 run chances) | 76% (19 of 25 run chances) | - |
| REAL kept by the vote | - | 63% (12 of 19 found) | - | 90% |
| Control-shard BLOCKING findings | 0 of 6 samples | 0 | 0 | - |

Every defect the vote dropped was found by 1 of 3 samples.

3 round-2 findings matched no planted defect. The blinded judge labeled 1 SUBJECTIVE, which the vote kept, and 2 REAL, of which the vote dropped 1. Both REAL ones were then fixed in the live tree.

Despite the full-read instruction, 2 of 21 round-2 s1 samples on multi-file shards missed files. One create-pr sample read 12 of 48 files and claimed all; one implement sample skipped every script and test.

Round 3 union recall: 63% (15 of 24 run chances), against 75% (18 of 24) for round 2 on the same chances, counting S10 as 2 runs. The receipt caught 3 partial reads, and in create-pr s1 every sample read all 48 files and still missed S3, S4 and S11. The per-defect table and the receipt catches are in the data file.

## Conclusions and decision

Decision: drop the vote. It fails the rule on recall alone, keeping 63% of REAL findings against the 90% bar, and the rule needs both conditions. It also showed no subjectivity filtering: the one SUBJECTIVE finding passed the vote.

The cause: most misses came from samples that never read the file holding one side of the contradiction. Agreement between samples therefore measured how much their reads overlapped, not whether a finding was true.

Same shard does not mean same reads. Each orchestrator handed its 3 samples one identical file list, but nothing forced a sample to open every file, so each read its own subset:

| Round | Shard | What the samples read |
|---|---|---|
| 1 | create-pr | Samples 2 and 3 never opened `references/post-push-changes.md`, so S11 got 1 vote of 3 |
| 1 | claude-md | No sample read AGENTS.md, its only file, in full |
| 2 | create-pr | One sample read 12 of 48 files, claiming all |
| 2 | implement | One sample skipped every script and test |
| 3 | implement | First try: 18 and 43 of 86 files; 86 of 86 on retry |
| 3 | quality-gate | An orchestrator forwarded only 40 of 58 files |

Consensus may still be useful, but this eval did not test it fairly. The vote was measured only in round 2, where reads were partial; round 3 forced full reads but scored the union alone.

Round 3 also shows full reads are not enough: in create-pr s1 every sample read all 48 files and still missed S3, S4 and S11. Whether a vote over samples that all read every file filters subjective findings is the open question.

Replacement: keep 3 samples per shard and report the union of their findings. In `--auto` mode, one fresh judge then rules on each finding, and the main session applies the accepted ones.

The read receipt fixes coverage, not recall. Samples that read every file still missed defects, so missed defects are not only a reading problem. The drop of 3 run chances from round 2 to round 3 (12 points) cannot be told apart from noise at 24 chances.

## Limitations

- Small n: 25 run-defect chances, so each moves a percentage by about 4 points.

- Seeded defects may be easier or harder to spot than natural ones; only S11 was natural, and no round-2 sample found it.

- compare-plan-and-tests s2 ran twice by accident: run A found S10 in 3 of 3 samples (kept), run B in 1 of 3 (dropped). Run B overwrote run A's files; both count.

- Samples ran on sonnet, and the judge labeled each unplanted finding in one pass only. Round-3 unmatched findings were not sent to a judge.

- Orchestrators did not always save sample reports as returned, so the receipt stays an unverified claim.
  - create-pr s1 and quality-gate s1 rebuilt `[READ]` lines from the file list, and 2 others condensed the sample text.

## Next steps

- Cross-check each sample's `[READ]` lines against the Read calls in its transcript, so the receipt cannot be retyped. Owner: harness maintainer.
  - This works in Claude Code only, since Codex keeps no comparable transcript.

- Re-measure the 2/3 vote on round-3 style runs, where the read receipt forces every sample to read every file, to test consensus without the partial-read confound. Owner: harness maintainer.

- Done: commit `74afd6522` drops `.json` data from shards, so `usage-audit` fell from 249 files to 76.

## Appendix (optional reading)

### Cost

About $32 for the runs plus about $8 for the judge. The basis is $0.41 per orchestrator run and $0.52 per sample run, from the 30-day usage report.

### How to rerun

1. Create a detached worktree at `8aad6e4f2`, or a newer base after checking that each planted side still exists.

2. Re-plant S1 to S10 from the defect table in the data file, keeping the answer key outside the worktree.

3. Run `consistency-shard-orchestrator` twice per shard with the full-read instruction, saving each voted report and the 3 raw sample reports.

4. Score each sample for the single-sample column, each voted report for Vote, and any-sample-found for Union; send unmatched BLOCKING findings to a blinded judge after `verify-quote.py`.

### Raw data

The planted-defect table and the full per-run tallies are in [vote-vs-union-eval-data.md](vote-vs-union-eval-data.md).
