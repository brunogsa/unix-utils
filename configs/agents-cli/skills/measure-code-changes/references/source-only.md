# Source-only PR metrics

Measure every declared metric on the files the pinned range changes. Coverage and CRAP read only imported LCOV, because source-only runs no repo test run.

Use the gate mutation and reuse arguments from [measurement preparation](metrics-leg.md)
when supplied. Policy exemptions and advisory budget skips leave mutation
unmeasured. Required coverage and tool failures still fail the gate.

A missing, crashed or independently timed-out tool yields a failing pessimistic
record. Expiry of the shared mutation deadline leaves unfinished ranges as
advisory budget skips.

A knip run that crashes in one package fails only that package's changed files, so the other packages keep their real dead-code findings. Their reason names the package and knip's error as a work-repo harness gap to report, not a defect in those files.

Resolve trusted parsers outside the clone and disable Git system and global
configuration for PRs. Reject analysis paths outside the checkout. Skip tool
discovery and full-suite execution. Eligible trusted gates may run selected
covering tests for mutation within the shared deadline.

Pass `--layers <map>` when a layer map exists, so dependency direction is judged against it.

```bash
measure-quality-metrics.py --diff <BASE>...<REVIEWED> --source-only
```

When proof supplies verified LCOV, add `--coverage-commit <REVIEWED>` and one `--coverage-lcov <report> <producer checkout root>` per compatible report. Use a producer root of `.` for reports with repo-relative paths. For paths relative to a workspace, use its repo-relative directory as the producer root.

Preserve `unmeasured_coverage_files` and omitted measurements in the verdict. Name the affected test scope whenever a receipt omits it.
