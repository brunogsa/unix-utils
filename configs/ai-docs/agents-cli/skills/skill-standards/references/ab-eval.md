# A/B eval of a skill or agent variant

Read this before designing or running an eval that compares two variants of a skill or agent workflow. Example: a 2/3 vote against a union of samples. Whether a skill triggers is a different question, covered by `eval-workflow.md`.

A worked example is the vote-vs-union record in the `harness-consistency-check` skill's assets.

## Before the runs

- [Instruction] Run every arm on a pinned, isolated corpus: a git worktree at a fixed commit.
  - [Why] Parallel sessions edit the live tree, so arms run minutes apart would otherwise read different files.

- [Instruction] Write down the decision rule and its threshold before the first run.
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

- [Instruction] Report results as counts, never only as percentages.
  - [Why] A count shows the sample size behind the rate.
  - [Example] 12/25, not 48%.
