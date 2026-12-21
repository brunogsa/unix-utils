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

`/quality-gate` moves its standalone files out of CWD. Selecting both sources could duplicate work from an older file left behind.
Only `/compare-plan-and-tests` run alone writes the standalone `test-sdd` fallback.

A standalone `metrics` verdict exists only on quality-gate's merge-fail fallback, where its section 4.1 moves the rendered metrics verdict and the judge file `metrics-judge_<ts>.md` back into CWD.

The rendered verdict contains no fixes. Its numbered deferred, tooling-ask and exception entries lack severity tags. Its raw records are unnumbered bullets.
The judge file's `[metrics]` findings identify fixes and cite their record keys. A dismissal means Skip for that raw record.
The file pattern above excludes the judge file.

The `scout` lens has no standalone source. On that fallback, `scout-leg_<ts>.md` stays in quality-gate's `<RUN_DIR>` and its tasks await the next gate run.

- **Default**: the winning source of each lens. Under `all`, the merged file contributes only for the lenses it wins.

- **Specific report** - Name its exact path and the finding IDs. This covers specialist verdicts such as `verdict_correctness-review_*` and older verdicts.

- **A lens has no source at all**: proceed with the others, saying so in the closing report (§6). A lens only a merged file covers is not missing.
  - If `<which ones>` explicitly named a missing lens, stop and tell the user that the lens has no report.
  - Never fabricate one by re-running the reviewer.

- **No lens has any file**: stop with a clear message - nothing to address yet, run `/quality-gate` or a single lens (`/refactor-check`, `/correctness-review`, `/compare-plan-and-tests`) first.
