
## Code-writing skills report

Use the [code-writing reporter](../scripts/code-writing-report.py) to generate this report.

Run this report on code-writing skills separately from audit Steps 0-7.

```bash
$S/code-writing-report.py [--counts <counts-file>] > <scratchpad>/code-writing.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/code-writing.txt; tail -60 <scratchpad>/code-writing.txt; exit "$rc"
```

- The report reads transcripts under `~/.claude/projects/*/` and the committed counts file.

  - It prints a row for each combination of skill and mode, then a line with each skill's 90th percentile.

  - The report hashes the transcript filename and skill together to get the run ID. It looks up the run's row by that ID.

  - A missing row means `pending`. Never interpret it as 0 defects.

- **Read `unavailable` as "the stores do not hold this measure", never as zero.**

  - Every defect rate shows `n/a` because the scripts do not count changed lines per run.

  - The report shows a cap beside a measure only when the skill's frontmatter declares it.
