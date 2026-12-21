# Compare skill or agent variants

Read this before designing or running a comparison of two skill or agent workflows. For example, compare keeping findings from at least two of three samples with keeping every distinct finding.

For trigger tests, follow the [evaluation workflow](../SKILL.md).

## The experiment report

- [Instruction] Use the [design-docs](../../design-docs/SKILL.md) experiment report rules when recording an eval.
  - [Why] Fixed sections make results comparable and prevent omissions of the decision rule or limitations.

- [Instruction] Save the report in the evaluated skill's `assets/` directory. For an agent, use the `assets/` directory of the skill that dispatches it.
  - [Why] The next editor can find the evidence beside the skill and avoid repeating the eval.

  - [Example] The `consistency-shard-orchestrator` report comparing majority voting with combining all findings is in the `harness-consistency-check` skill's assets.

- [Instruction] Commit the data for each run with the report. Put it in the appendix or link to a file beside the report.
  - [Why] Deleting a transcript or clearing `/tmp` can erase the only data readers could use to verify the numbers.

  - [Example] The data file beside that report lists the defects added for the test and the counts for every run.

## Before the runs

- [Instruction] Test each variant on the same fixed inputs in a Git worktree at the same commit.
  - [Why] Other sessions can edit the working files between runs, even minutes apart.

- [Instruction] Require a strict operating system sandbox for every noninteractive run. Follow the [Claude Code launch instructions](claude-code.md) for that client. Stop if isolation is unavailable.
  - [Why] A worktree cannot isolate the filesystem. On 2026-12-19 an evaluation deleted most of the home directory.

- [Instruction] Before the first run, record the hypothesis and decision rule in the experiment plan. Include the threshold and what counts as inconclusive.
  - [Why] Choosing a rule after seeing the results can favor the variant you already prefer.

- [Instruction] If there are too few real defects to measure recall, add known defects and record them in an answer key.
  - [Why] With few defects, one miss can change recall by more than the difference between variants.

- [Instruction] Run at most 16 subagents at once. Count every subagent they start, at every level.
  - [Why] Extra subagents wait or fail to start. That distorts timings and can cost you samples.
  - [Example] An agent that starts 3 others uses 4 slots in total, so you can run 4 such samples at once.

- [Instruction] Give every run its own output path.
  - [Why] A duplicate run once overwrote an earlier run's files.

## Judging the results

- [Instruction] Hide which variant produced each finding from the judge. Use the same scoring rules and a small, fixed set of labels.
  - [Why] Knowing the variant or inventing labels can lead a judge to favor the expected winner.

- [Instruction] Verify each finding's quote against the file before counting it.
  - [Why] A fabricated quote would otherwise score as a true finding.

- [Instruction] Verify that each run read its inputs. Check the transcript or file access log.
  - [Why] A run that skimmed the files can look like one that checked them and found nothing.

- [Instruction] Never decide based on one run per variant. Repeat the tests until chance variation in one run cannot reverse the verdict.
  - [Why] Results can vary more between runs of one variant than between variants.

- [Instruction] Compare the gap between variants with the gap between two runs of one variant. If the first gap is no larger, treat it as noise and never decide on it.
  - [Why] Sampling alone can explain a difference of that size.

  - [Example] With 24 chances to find defects, each changes recall by about 4 percentage points. The voting comparison treated a drop of 3 finds as noise.

- [Instruction] Report results as counts, never only as percentages.
  - [Why] A count shows the sample size behind the rate.
  - [Example] Report 12 of 25 alongside 48%.
