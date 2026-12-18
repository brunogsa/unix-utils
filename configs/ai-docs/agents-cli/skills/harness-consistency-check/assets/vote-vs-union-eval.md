# Eval: 2/3 majority vote vs union of samples in the consistency check

This file records the eval that removed the 2/3 majority vote from the consistency check's shard orchestrator. Nothing in the skill links here; it exists so a later reader can find the method, numbers and reasoning without the original session. The defect table and full tallies live in [vote-vs-union-eval-data.md](vote-vs-union-eval-data.md).

## Executive summary

The consistency check audits the harness's skills and instruction files for rules that contradict each other. It splits the repo into shards and has 3 independent samples read each shard. Until this eval, a finding was kept only if at least 2 of the 3 samples filed it. That vote was meant to filter out subjective findings.

To test the vote, we planted contradictions in an isolated copy of the repo and ran the check on it. The vote found 48% of the planted defects, against 76% for the union of the same 3 samples, and it filtered out no subjective findings.

So the vote was dropped. The check now keeps the union, and one fresh judge rules on each finding in `--auto` mode.

Most misses came from samples that skipped the file holding one side of a contradiction. Agreement between samples therefore measured how much their reads overlapped, not whether a finding was true.

A third round made each sample list every file it read in full, as a read receipt. The receipt caught 3 partial reads and forced full reads on retry.

Recall still did not rise: the union found 15 of 24 run chances, against 18 of 24 before. 4 planted defects were missed even by samples that read every file, so full reads fix coverage, not recall.

One point stays open. The receipt is self-reported, and the orchestrator retypes it before the check runs. Checking it against the Read calls in each sample's session log would make it tamper-proof, but that works only in Claude Code.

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

## Question and decision

The eval ran in December 2026. It asked: does the 2/3 majority vote in `consistency-shard-orchestrator` lower subjective and false BLOCKING findings enough to pay for 3 `consistency-ensemble-child` samples per shard?

It decided the vote's fate.

## Method

**Corpus.** All runs read this repo at commit `8aad6e4f2` in isolated worktrees, since parallel sessions were editing the live tree.

**Shards.** 8 shards were picked:

- `claude-md` (the AGENTS.md shard);

- the 3 largest skills by prose: `implement`, `create-pr`, `quality-gate`;

- 4 picked at random with `random.seed(35)`: `task-status-markers`, `personal-cli-discovery`, `compare-plan-and-tests`, `personal-environment`.

Deviation: `usage-audit` was the largest shard by words (244,116), but 177 of its 249 files are `usage-history` JSON data. It was skipped as unrepresentative.

**Arms.** Arm A (vote) is each orchestrator run's 2/3 vote over its 3 child samples. Arm B (single sample) is each raw child report taken alone. Union, derived from the same runs, counts a finding if any of a run's 3 samples filed it.

**Decision rule, fixed before any run.** Keep the vote only if both hold; otherwise drop it:

- arm A's SUBJECTIVE+FALSE share is at least 15 points lower than arm B's;

- arm A keeps at least 90% of the distinct REAL findings that either arm found.

**Judge.** A blinded opus `reviewer` labels the pooled, deduplicated BLOCKING findings per shard, never seeing which arm produced each. `verify-quote.py` runs first; a finding whose quote fails it is FALSE without judgment. The labels REAL, SUBJECTIVE and FALSE are defined in the Glossary.

## Round 1: natural defects (superseded)

Round 1 ran 8 voted runs (24 child samples) on the unmodified corpus.

- 1 of 24 samples filed a BLOCKING finding, the REAL defect later called S11 in the data file.

- The vote dropped it at 1 of 3 votes, because children 2 and 3 never read the file holding it.

- Every digest reported partial reads; no claude-md child read AGENTS.md in full.

The user objected that one finding cannot decide the rule, so a seeded round superseded round 1. Reaching about 10 REAL findings by plain reruns would have taken about 240 samples.

## Round 2: seeded defects

A second detached worktree at `8aad6e4f2` received 10 planted BLOCKING-grade cross-file contradictions (S1 to S10). The round-1 flowchart defect was still present at that commit, so it counted as an 11th known defect (S11). The answer key lived outside the worktree so no sample could read it.

Each child was told to read every file of its shard in full and list them; a child that skipped a file had its report marked INCOMPLETE. Each shard got 2 orchestrator runs (s1 and s2), 16 runs in all. claude-md got no plant, since its shard lists only AGENTS.md, which no plant could edit; it served as the false-finding control.

## Results

Recall per arm, over the 11 known defects:

- Single sample: 41 of 75 sample chances, 55%.

- Vote: 12 of 25 run chances, 48%.

- Union of 3 samples: 19 of 25 run chances, 76%.

- The vote kept 12 of the 19 run-defects some sample found, 63%, against the 90% bar. Every drop was a defect found by 1 of 3 samples.

False findings: the claude-md control shard filed 0 BLOCKING findings in 6 of 6 samples.

Skimming: despite the full-read instruction, 2 of 21 s1 samples on multi-file shards missed files. One create-pr child read 12 of 48 files and claimed all; one implement child skipped every script and test.

3 findings matched no planted defect. The blinded judge labeled 1 SUBJECTIVE, which the vote kept, and 2 REAL, of which the vote dropped 1. Both REAL ones were then fixed in the live tree.

## Conclusions

The vote fails the rule on recall alone (63% against 90%, and the rule needs both conditions), and it showed no subjectivity filtering.

The cause: most misses came from samples that never read the file holding one side of the contradiction. Agreement between samples therefore measured how much their reads overlapped, not whether a finding was true.

Replacement chosen: keep 3 samples per shard and report the union of their findings. In `--auto` mode, one fresh judge then rules on each finding, and the main session applies the accepted ones.

Follow-up: reading discipline. A read receipt, where each child proves which files it read in full, targets the root cause that the full-read instruction alone did not fix.

## Round 3: read receipt

Same seeded worktree and corpus, re-run after commits `6ec6bf258` (`check-read-receipt.py`) and `5ff37c2c7` (each child ends its report with one `[READ]` line per file read in full; the orchestrator re-dispatches a child once with its MISSING files). 16 orchestrator runs, s1 and s2 per shard, union arm only.

Union recall: 15 of 24 run chances, 63%. Round 2 on the same 24 chances (counting S10 as 2 runs): 18 of 24, 75%.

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

False findings: the claude-md control shard filed 0 BLOCKING findings in both runs.

The receipt caught skimming. 2 children failed it on the first try (implement s1 read 18 of 86, implement s2 read 43 of 86) and passed 86/86 on the retry.

It also caught one orchestrator that forwarded only 40 of quality-gate's 58 files to its children.

In create-pr s1, the transcripts show every child read all 48 files and still missed S3, S4 and S11. Missed defects are therefore not only a reading problem.

Orchestrators did not always save child reports as returned. create-pr s1 and quality-gate s1 rebuilt `[READ]` lines from the manifest, and personal-cli-discovery s2 and task-status-markers s2 condensed the child text.

Commit `49228943d` forbids that, but the orchestrator still retypes the text, so the receipt stays an unverified claim. Only a cross-check against the Read calls in each child's transcript would make it deterministic, and that works in Claude Code only.

Conclusion: the receipt fixes coverage, not recall. The drop of 3 run chances (12 points) cannot be told apart from noise at 24 chances. Unmatched findings were not sent to a judge this round.

## Caveats

- Small n: 25 run-defect chances, so each moves a percentage by about 4 points.

- Seeded defects may be easier or harder to spot than natural ones; only S11 was natural, and no round-2 sample found it.

- compare-plan-and-tests s2 ran twice by accident: run A found S10 in 3/3 (kept), run B in 1/3 (dropped). Run B overwrote run A's files; both count.

- Children ran on sonnet, and the judge labeled each unplanted finding in one pass only.

## Cost

About $32 for the runs plus about $8 for the judge. The basis is $0.41 per orchestrator run and $0.52 per child run, from the 30-day usage report.

## How to rerun

1. Create a detached worktree at `8aad6e4f2`, or a newer base after checking that each planted side still exists.

2. Re-plant S1 to S10 from the defect table in the data file, keeping the answer key outside the worktree.

3. Run `consistency-shard-orchestrator` twice per shard with the full-read instruction, saving each voted report and the 3 raw child reports.

4. Score each child for the single-sample column, each voted report for Vote, and any-child-found for Union; send unmatched BLOCKING findings to a blinded judge after `verify-quote.py`.
