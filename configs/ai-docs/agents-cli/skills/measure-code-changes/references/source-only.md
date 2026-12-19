# Source-only PR metrics

Measure every declared metric on the files the pinned range changes. Coverage and CRAP read only imported LCOV, because source-only runs no repo test run.

Add `--mutation` in trusted runs. It times each file's related tests and multiplies that by the file's mutant count on the changed lines. The default time budget is disabled pending the user's decision on the configured 300-second limit. With an explicit `--mutation-budget`, only files whose estimate fits the remaining budget run. Excluded files get a failing `mutation: not run, estimate N min` record.

An untrusted PR omits `--mutation`, so its JSON lists mutation in `omitted_measurements`, and that counts as a failing finding.

A missing, crashed or timed-out tool yields a failing pessimistic record, never a skip, so a broken tool cannot pass the gate.

A knip run that crashes in one package fails only that package's changed files, so the other packages keep their real dead-code findings. Their reason names the package and knip's error as a work-repo harness gap to report, not a defect in those files.

Resolve trusted parsers outside the clone and disable Git system and global configuration for PRs. Reject analysis paths outside the checkout. Skip tool discovery and test execution.

Pass `--layers <map>` when a layer map exists, so dependency direction is judged against it.

```bash
measure-quality-metrics.py --diff <BASE>...<REVIEWED> --source-only
```

When proof supplies verified LCOV, add `--coverage-commit <REVIEWED>` and one `--coverage-lcov <report> <producer checkout root>` per compatible report. Use a producer root of `.` for reports with repo-relative paths. For paths relative to a workspace, use its repo-relative directory as the producer root.

Preserve `unmeasured_coverage_files` and omitted measurements in the verdict. Name the affected test scope whenever a receipt omits it.
