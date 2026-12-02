# Targeted local tests for a PR review

## Decide from the evidence

Keep the [proof inventory](../../proof-review/references/prepare-proof.md#github-pr).
For each gap record the scenario, required evidence, available CI and decision.

| Inventory result | Local execution |
| --- | --- |
| Complete CI evidence, any tier | Skip. |
| Gap, Low risk | Report the gap with source and CI evidence. |
| Gap, Medium risk | Run only when the reviewer names a finding or risk judgment the result could change. |
| Gap, High risk | Attempt every relevant, supported affected check. |

Keep the required proof depth when a fallback can verify only part of a scenario. A targeted unit check cannot stand in for an omitted integration run.

## Run the eligible tests

- Use a second private clone at the pinned SHA. Keep the review clone read-only to workers. Recheck the test clone's HEAD before dependency installation and test execution.

- Inspect install and test scripts, hooks, configuration and fixtures before execution.
  Install from the lockfile. Use a temporary home and only required tool paths and test values.
  Exclude GitHub and cloud credentials, workspace secrets and production configuration.

- Use the repo's declared commands, config and test class for the affected workspace.
  Select changed specs and tests the repo-aware selector links to changed source.
  Apply the same execution policy to test discovery when it loads project code.

- For a Jest workspace, run `scripts/select-pr-jest-tests.py --repo CLONE --base MERGE_BASE --head HEAD --workspace WORKSPACE --kind unit`
  from the harness. Use `--kind integration` only when that test class has isolated dependencies.
  Pass pinned Jest configuration arguments as repeated `--jest-arg=FLAG` values when needed.

- Pass an explicit, nonempty path list. If selection fails or can't bound the result, report the gap.
  Skip wrappers that ignore the selection and never fall back to the full suite.

- Check install, discovery, tests and fixtures for shared mutable resources.
  Require review-specific names, ports and state for Docker, databases and LocalStack.
  Skip tests with shared, occupied or uncertain dependencies and keep the independent ones.
  Apply this to all test classes.

- Skip destructive or unscoped setup and teardown. Integrator's `docker:clean` prunes volumes globally.
  Set up, check and clean only resources owned by the current run.

- Use the existing headroom and heavy-command rules. Keep installs, logs, coverage and fixtures private.
  Skip shared fixtures even when no other review is active.

## Record scope and results

- Use the [proof receipt runner](../../proof-review/references/prepare-proof.md#local-checkout).
  Record selected tests and excluded scope with the reasons. Capture LCOV from the same run.

- For a red check, prefer equivalent CI at the merge base.
  If attribution is needed, rerun only the eligible tests on the base with the same fixture.
  Missing tests and unavailable fixtures make the comparison incomplete.

- Pass the coverage path, producer checkout root, exact head and scope to metrics.
  Mark missing report data as unmeasured. Record test failures even if a report was produced.
