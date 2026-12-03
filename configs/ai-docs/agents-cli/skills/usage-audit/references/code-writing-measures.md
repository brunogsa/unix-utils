
## Code-writing skills report

A separate report on the skills that write code, outside the run order above. It adds no step; Steps 0-7 stay as they are.

```bash
$S/code-writing-report.py [--counts <counts-file>] > <scratchpad>/code-writing.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/code-writing.txt; tail -60 <scratchpad>/code-writing.txt; exit "$rc"
```

- **It reads the transcripts under `~/.claude/projects/*/` and the committed counts file.**

  - It prints one row per skill and mode, then each skill's 90th-percentile line.

  - A run's counts row is found by an id hashed from its transcript file name and skill.

  - A run with no row yet reads `pending`, never 0 defects.

- **Read `unavailable` as "the stores do not hold this measure", never as zero.**

  - No code yet counts a run's changed lines, so every defect rate prints `n/a`.

  - A cap prints beside a measure only when the skill's frontmatter declares it.
