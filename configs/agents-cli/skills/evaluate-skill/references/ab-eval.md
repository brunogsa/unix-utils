# Compare skill or agent variants

Read this before designing or running a comparison of two skill or agent workflows. For example, compare keeping findings from at least two of three samples with keeping every distinct finding.

For trigger tests, follow the [evaluation workflow](../SKILL.md).

## The experiment report

- Use the [design-docs](../../design-docs/SKILL.md) experiment report rules when recording an eval.
  - Fixed sections make results comparable and prevent omissions of the decision rule or limitations.

- Save the report in the evaluated skill's `assets/` directory. For an agent, use the `assets/` directory of the skill that dispatches it.
  - The next editor can find the evidence beside the skill and avoid repeating the eval.

  - Example. The `consistency-shard-orchestrator` report comparing majority voting with combining all findings is in the `harness-consistency-check` skill's assets.

- Commit the data for each run with the report. Put it in the appendix or link to a file beside the report.
  - Deleting a transcript or clearing `/tmp` can erase the only data readers could use to verify the numbers.

  - Example. The data file beside that report lists the defects added for the test and the counts for every run.

## Before the runs

- Test each variant on the same fixed inputs in a separate clean detached worktree at the same verified commit.
  - Other sessions can edit the working files between runs, even minutes apart.

  - Use [git-worktrees](../../git-worktrees/SKILL.md) to reserve each run and its peak helpers together, then create and inspect the checkout. Queue blocked runs without using the main checkout.

  - Keep outputs outside the checkout. After recording results and confirming all writers stopped, return each disposable checkout through `git-worktrees`. Preserve and report uncertain or changed trees.

- Require a strict operating system sandbox for every noninteractive run. Follow the [Claude Code launch instructions](claude-code.md) for that client. Stop if isolation is unavailable.
  - A worktree cannot isolate the filesystem. On 2026-12-19 an evaluation deleted most of the home directory.

- Before the first run, record the hypothesis and decision rule in the experiment plan. Include the threshold and what counts as inconclusive.
  - Choosing a rule after seeing the results can favor the variant you already prefer.

- If there are too few real defects to measure recall, add known defects and record them in an answer key.
  - With few defects, one miss can change recall by more than the difference between variants.

- Run at most 16 subagents at once. Count every subagent they start, at every level.
  - Extra subagents wait or fail to start. That distorts timings and can cost you samples.
  - Example. An agent that starts 3 others uses 4 slots in total, so you can run 4 such samples at once.

- Give every run its own output path.
  - A duplicate run once overwrote an earlier run's files.

## Judging the results

- Hide which variant produced each finding from the judge. Use the same scoring rules and a small, fixed set of labels.
  - Knowing the variant or inventing labels can lead a judge to favor the expected winner.

- Verify each finding's quote against the file before counting it.
  - A fabricated quote would otherwise score as a true finding.

- Verify that each run read its inputs. Check the transcript or file access log.
  - A run that skimmed the files can look like one that checked them and found nothing.

- Never decide based on one run per variant. Repeat the tests until chance variation in one run cannot reverse the verdict.
  - Results can vary more between runs of one variant than between variants.

- Compare the gap between variants with the gap between two runs of one variant. If the first gap is no larger, treat it as noise and never decide on it.
  - Sampling alone can explain a difference of that size.

  - Example. With 24 chances to find defects, each changes recall by about 4 percentage points. The voting comparison treated a drop of 3 finds as noise.

- Report results as counts, never only as percentages.
  - A count shows the sample size behind the rate.
  - Example. Report 12 of 25 alongside 48%.
