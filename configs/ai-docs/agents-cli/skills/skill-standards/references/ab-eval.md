# A/B eval of a skill or agent variant

Read this before designing or running an eval that compares two variants of a skill or agent workflow. Example: a 2/3 vote against a union of samples. Whether a skill triggers is a different question, covered by `eval-workflow.md`.

## The experiment report

- [Instruction] Use the [design-docs](../../design-docs/SKILL.md) experiment report rules when recording an eval.
  - [Why] Fixed sections make records comparable, and a free outline tends to drop the decision rule or the limitations.

- [Instruction] Save the report in the `assets/` of the skill the eval studied, or for an agent, of the skill that dispatches it.
  - [Why] Whoever changes that skill next finds the evidence beside it, instead of repeating an eval nobody can locate.

  - [Example] The vote-vs-union eval of `consistency-shard-orchestrator` sits in the `harness-consistency-check` skill's assets.

- [Instruction] Commit the eval's per-run data with the report, inline in its appendix or in a linked file beside it.
  - [Why] Data in /tmp or a transcript is deleted with them, leaving numbers no reader can recheck.

  - [Example] That eval's data file, beside its report, holds the planted-defect table and every run's tallies.

## Before the runs

- [Instruction] Run every arm on a pinned corpus: a git worktree at a fixed commit.
  - [Why] Parallel sessions edit the live tree, so arms run minutes apart would otherwise read different files.

- [Instruction] Launch every headless arm with `claude -p --settings ~/unix-utils/configs/ai-docs/agents-cli/sandbox/headless-strict.settings.json`, which turns on the strict OS sandbox.
  - [Why] A worktree pins files but leaves the filesystem open: on 2026-12-19 an eval test ran `$(rm -rf ~)` and deleted most of the home folder.

- [Instruction] Write the hypothesis and the decision rule, threshold and inconclusive outcome included, into the experiment plan before the first run.
  - [Why] A rule picked after seeing the numbers bends to fit whichever arm you already prefer.

- [Instruction] Seed known defects with an answer key when natural defects are too rare to measure recall.
  - [Why] With few natural defects, one hit or miss swings recall more than the variants differ.

- [Instruction] Size each wave to the 16-concurrent-subagent limit, counting every nested child.
  - [Why] Dispatches past the limit queue or fail, which skews timing and can drop samples.
  - [Example] An orchestrator with 3 children uses 4 slots, so 4 such samples fill one wave.

- [Instruction] Give every run its own output path.
  - [Why] A duplicate run once overwrote an earlier run's files, silently replacing its data.

## Judging the results

- [Instruction] Judge findings with a blinded rubric that uses a small fixed label set.
  - [Why] A judge who knows the arm, or can invent labels, drifts toward the expected winner.

- [Instruction] Verify each finding's quote against the file before counting it.
  - [Why] A fabricated quote would otherwise score as a true finding.

- [Instruction] Check that each sample actually read its inputs, for example with a read receipt a script verifies.
  - [Why] A sample that skimmed looks identical to one that found nothing.

- [Instruction] Never decide on one run per arm; run enough that one sample's noise cannot flip the verdict.
  - [Why] Sample-to-sample variance in a single arm can exceed the gap between arms.

- [Instruction] Call a gap between arms noise, and never decide on it, when it is no larger than the gap between two runs of the same arm.
  - [Why] Two runs of one arm differ only by sampling luck, so a gap that size says nothing about the variants.

  - [Example] At 24 chances each chance moves recall about 4 points, so the vote-vs-union eval called a 3-chance drop noise.

- [Instruction] Report results as counts, never only as percentages.
  - [Why] A count shows the sample size behind the rate.
  - [Example] 12/25, not 48%.
