# Source-only PR metrics

Measure size, nesting, parameters, cognitive complexity and Git churn over the pinned range.
Resolve trusted parsers outside the clone and disable Git system and global configuration for PRs.
Reject analysis paths outside the checkout. Skip tool discovery, layer inference and project execution.

```bash
measure-quality-metrics.py --diff <BASE>...<REVIEWED> --source-only
```

When proof supplies verified LCOV, add `--coverage-commit <REVIEWED>` and one
`--coverage-lcov <report> <producer checkout root>` per compatible report.
Use a producer root of `.` for reports with repo-relative paths.
For paths relative to a workspace, use its repo-relative directory as the producer root.

Preserve `unmeasured_coverage_files` and omitted measurements in the verdict.
Name the affected test scope whenever a receipt omits it.
