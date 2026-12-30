# Targeted local tests for a PR review

## Decide from the evidence

Ask [proof-review](../../proof-review/SKILL.md) for this PR's proof inventory. For each gap, record the scenario, required evidence, available CI results and your decision.

| Inventory result | Local execution |
| --- | --- |
| Complete CI evidence, any tier | Skip. |
| Gap, Low risk | Report the gap with source and CI evidence. |
| Gap, Medium risk | Run only when the reviewer names a finding or risk judgment the result could change. |
| Gap, High risk or failed assessment (`Unknown`) | Attempt every supported check relevant to the affected code. |

Keep the original evidence requirements even if a local test covers only part of a scenario. A targeted unit test cannot replace a missing integration run.

## Run the eligible tests

- Use a second private clone at the pinned SHA. Keep the review clone read-only to workers. Recheck the test clone's HEAD before dependency installation and test execution.

- Inspect install and test scripts, hooks, configuration and fixtures before execution. Install from the lockfile.

  Use a temporary home with only required tool paths and test values. Exclude GitHub and cloud credentials, workspace secrets and production configuration.

- Use the repository's declared commands, configuration and test class for the affected workspace. Select changed specs and tests that the repository-aware selector links to changed source.

  Apply the same execution rules to test discovery whenever it loads project code.

- For a Jest workspace, run `scripts/select-pr-jest-tests.py --repo CLONE --base MERGE_BASE --head HEAD --workspace WORKSPACE --kind unit` from the harness.

  Use `--kind integration` only when that test class has isolated dependencies. Pass pinned Jest configuration arguments as repeated `--jest-arg=FLAG` values when needed.

- Pass an explicit, nonempty path list. Report a gap if selection fails or cannot limit the paths. Skip wrappers that ignore the selection. Never fall back to the full suite.

- For every test class, check installation, discovery, tests and fixtures for resources that other runs can also change.

  Require separate names, ports and state for this review's Docker, databases and LocalStack. Skip tests with shared, occupied or uncertain dependencies and keep the independent ones.

- Skip destructive or unscoped setup and teardown. Integrator's `docker:clean` prunes volumes globally. Set up, check and clean only resources owned by this run.

- Follow the existing headroom and heavy-command rules. Keep installs, logs, coverage and fixtures private. Skip shared fixtures even when no other review is active.

## Record scope and results

- Ask proof-review for a proof receipt for the local checkout. Record which tests you selected, what you excluded and why. Capture LCOV from the same run.

- If a check fails, prefer equivalent CI results at the merge base. If you need to identify the cause, rerun only eligible tests on the base with the same fixture.

  Missing tests and unavailable fixtures make the comparison incomplete.

- Give metrics the coverage path, root of the checkout that produced it, exact head and scope. Mark missing data as unmeasured. Record test failures even if the run produced a report.
