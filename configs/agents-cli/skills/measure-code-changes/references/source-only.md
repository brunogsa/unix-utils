# Source-only PR metrics

Measure every declared metric on files changed between the specified commits. Source-only runs skip the repository test suite, so coverage and CRAP use only imported LCOV.

When supplied, use the gate’s mutation and report reuse arguments from [measurement preparation](metrics-leg.md).

Mutation remains unmeasured for work skipped by policy or for lack of time. Failures in required coverage checks or tools still fail the gate.

A missing tool, crash or independent timeout requires a failing pessimistic record. If the shared mutation deadline expires, report unfinished ranges as skipped for lack of time. Those skips are advisory.

If knip crashes in one package, fail only that package's changed files. Other packages keep their dead-code findings.

Name the package and knip error in the reason. Report a gap in the repository's tooling and avoid attributing the crash to those files.

For PRs, resolve trusted parsers outside the clone and disable Git system and global configuration. Reject analysis paths outside the checkout.

Skip tool discovery and the full test suite. Eligible trusted gates may run selected tests that cover mutated code within the shared deadline.

Pass `--layers <map>` when a layer map exists, so dependency direction is judged against it.

```bash
measure-quality-metrics.py --diff <BASE>...<REVIEWED> --source-only
```

When proof supplies verified LCOV, add `--coverage-commit <REVIEWED>` and one `--coverage-lcov <report> <producer checkout root>` per compatible report.

Use `.` as the producer root for repo-relative paths. For workspace-relative paths, use the workspace's repo-relative directory.

Preserve `unmeasured_coverage_files` and omitted measurements in the verdict. Name the affected test scope whenever a receipt omits it.
