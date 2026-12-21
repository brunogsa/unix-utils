# Source-only PR metrics

Measure every declared metric on files changed in the pinned range. Source-only runs skip the repository test suite, so coverage and CRAP use only imported LCOV.

Use the gate mutation and reuse arguments from [measurement preparation](metrics-leg.md) when supplied. Policy exemptions and advisory budget skips leave mutation unmeasured. Required coverage and tool failures still fail the gate.

A missing tool, crash or independent timeout produces a failing pessimistic record. When the shared mutation deadline expires, report unfinished ranges as advisory budget skips.

If knip crashes in one package, fail only that package's changed files. Other packages keep their dead-code findings.
Name the package and knip error in the reason. Report a gap in the repository's tooling and avoid attributing the crash to those files.

For PRs, resolve trusted parsers outside the clone and disable Git system and global configuration. Reject analysis paths outside the checkout.
Skip tool discovery and full-suite execution. Eligible trusted gates may run selected covering tests for mutation within the shared deadline.

Pass `--layers <map>` when a layer map exists, so dependency direction is judged against it.

```bash
measure-quality-metrics.py --diff <BASE>...<REVIEWED> --source-only
```

When proof supplies verified LCOV, add `--coverage-commit <REVIEWED>` and one `--coverage-lcov <report> <producer checkout root>` per compatible report.
Use `.` as the producer root for repo-relative paths. For workspace-relative paths, use the workspace's repo-relative directory.

Preserve `unmeasured_coverage_files` and omitted measurements in the verdict. Name the affected test scope whenever a receipt omits it.
