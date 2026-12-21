# Locating the verdict files - every selection except marked mode

Loaded by `SKILL.md` §1 for every selection except marked mode.

```bash
ls -1 verdict_refactor_*.md verdict_auto-review_*.md verdict_test-sdd_*.md verdict_quality-gate_*.md verdict_metrics_*.md 2>/dev/null
```

Each lens can have multiple versions across branches. Files use `verdict_<lens>_<branch>_YYYY-MM-DD_HH:MM.md`. Treat `quality-gate` as another lens.

A `verdict_quality-gate_*.md` file can supply all five lenses, `refactor`, `auto-review`, `test-sdd`, `metrics` and `scout`.
For each lens, choose only the more recent of the following sources by modification time (`ls -t`). Never sort by filename.

- Findings tagged with that lens in the newest merged file, including `[test-sdd]`, `[metrics]` and `[scout]` entries.
- The newest standalone `verdict_<lens>_*.md`.

`/quality-gate` moves standalone files out of the working directory. Using both sources could repeat work from an older file left behind.
Only `/compare-plan-and-tests` run alone writes the standalone `test-sdd` fallback.

A standalone `metrics` verdict appears only when quality-gate's merge fails. Its §4.1 then returns the rendered metrics verdict and the judge file `metrics-judge_<ts>.md` to the working directory.

The rendered verdict contains no fixes. Its numbered deferred, tooling-ask and exception entries lack severity tags. Its raw records are unnumbered bullets.
The judge file's `[metrics]` findings identify fixes and cite their record keys. A dismissal means Skip for that raw record.
The file pattern above excludes the judge file.

The `scout` lens has no standalone source. On that fallback, `scout-leg_<ts>.md` stays in quality-gate's `<RUN_DIR>` and its tasks await the next gate run.

- **By default**, use the newest source for each lens. Under `all`, use the merged file for a lens if it's the only source or newer than the standalone file.

- **Specific report** - Name its exact path and the finding IDs. This covers specialist verdicts such as `verdict_correctness-review_*` and older verdicts.

- **If a lens has no source**, continue with the others and report the missing lens in §6. A merged file counts as a source.
  - If `<which ones>` explicitly named a missing lens, stop and tell the user that the lens has no report.
  - Never fabricate one by re-running the reviewer.

- **If no lens has a file**, stop. Explain that there's nothing to address yet. Suggest running `/quality-gate` or a single review (`/refactor-check`, `/correctness-review`, `/compare-plan-and-tests`) first.
