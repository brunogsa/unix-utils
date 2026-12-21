# A/B eval of a skill or agent variant

Read this before designing or running a comparison of two skill or agent workflows, such as a 2/3 vote against a union of samples.

For tests of whether a skill triggers, see `eval-workflow.md`.

## The experiment report

- [Instruction] Use the [design-docs](../../design-docs/SKILL.md) experiment report rules when recording an eval.
  - [Why] Fixed sections make results comparable and prevent omissions of the decision rule or limitations.

- [Instruction] Save the report in the evaluated skill's `assets/` directory. For an agent, use the `assets/` directory of the skill that dispatches it.
  - [Why] The next editor can find the evidence beside the skill and avoid repeating the eval.

  - [Example] The vote-vs-union eval of `consistency-shard-orchestrator` sits in the `harness-consistency-check` skill's assets.

- [Instruction] Commit the eval's per-run data with the report, inline in its appendix or in a linked file beside it.
  - [Why] Deleting a transcript or clearing `/tmp` can erase the only data readers could use to verify the numbers.

  - [Example] That eval's data file, beside its report, holds the planted-defect table and every run's tallies.

## Before the runs

- [Instruction] Run every arm on the same pinned corpus in a Git worktree at a fixed commit.
  - [Why] Parallel sessions edit the live tree, so arms run minutes apart would otherwise read different files.

- [Instruction] Launch every headless arm with `claude -p --settings ~/unix-utils/configs/agents-cli/sandbox/headless-strict.settings.json`, which turns on the strict OS sandbox.
  - [Why] A worktree cannot isolate the filesystem. On 2026-12-19 an eval's `$(rm -rf ~)` deleted most of the home folder.

- [Instruction] Before the first run, record the hypothesis and decision rule in the experiment plan. Include the threshold and what counts as inconclusive.
  - [Why] Selecting a rule after seeing the results can favor the arm you already prefer.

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

- [Instruction] Verify that each sample read its inputs, for example with a read receipt checked by a script.
  - [Why] A sample that skimmed looks identical to one that found nothing.

- [Instruction] Never decide on one run per arm. Run enough samples that noise in one cannot reverse the verdict.
  - [Why] Sample-to-sample variance in a single arm can exceed the gap between arms.

- [Instruction] Treat a gap between arms as noise if it is no larger than the gap between two runs of the same arm. Never decide on that gap.
  - [Why] Sampling alone can explain a difference of that size.

  - [Example] At 24 chances each chance moves recall about 4 points, so the vote-vs-union eval called a 3-chance drop noise.

- [Instruction] Report results as counts, never only as percentages.
  - [Why] A count shows the sample size behind the rate.
  - [Example] 12/25, not 48%.
