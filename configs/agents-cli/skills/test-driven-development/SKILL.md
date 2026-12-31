---
name: test-driven-development
description: "Canonical red-green-refactor TDD/BDD discipline. USE when user says 'TDD this' / 'BDD that' / 'test-first' / 'test-driven' / 'red-green'."
user-invocable: false
---

# Test-Driven Development

Give each task one coordinator. Follow [three-step dispatch](references/three-step-dispatch.md) to keep test writing, independent RED verification and implementation separate.

**Load `test-standards` before writing the first test**. It covers titles, mock data, parametrized suites and anti-patterns. Use it to choose integration, unit, e2e or manual tests.

**Reproduce bugs before fixing them.** Apply [debug standards](../debug-standards/SKILL.md). Keep a permanent regression test unless the [temporary check exception](#temporary-regression-checks) applies.

---

## Green baseline first

The coordinator applies [fast checks](../test-standards/SKILL.md) and confirms the existing test and lint results before dispatch. Reuse a verified baseline for the same revision and scope. Keep suite runs with the caller.

If you start with a failing suite, you can mistake an existing failure for a regression.

If the existing checks fail, use [debug standards](../debug-standards/SKILL.md) to isolate the failure without disturbing unrelated edits. Record existing failures before adding your own failing test.

---

## Select exact cases

For permanent tests, keep the repository's declared runner and prerequisites. Narrow Verification even when the caller names a whole file, directory or suite. Map each planned case to its exact runnable test ID, including the parameter value.

- The writer loads only the cases it added. Mark every assigned existing case as existing and leave it for the verifier. With no additions, omit the load run.

- The independent verifier runs exactly the full RED assignment, including existing failures. Keep neighboring tests out of both runs.

- GREEN reruns every accepted RED case. Identify any related tests selected for potential side effects separately. Keep full runs and agreed final checks with the caller.

Use the runner's exact selectors. For `./configs/agents-cli/run-tests.py`, pass only pytest leaf IDs as targets, one per case. Quote parameterized IDs, for example `./configs/agents-cli/run-tests.py 'path.py::test_name[param]'`. Inside a single-quoted capture argument use `'./configs/agents-cli/run-tests.py "path.py::test_name[param]"'`.

Compare the requested IDs with the cases that ran. This runner prints `pytest case: <nodeid>` relative to `configs/agents-cli`. Check each result separately. Totals alone cannot identify a case. Other projects use their own exact selectors and per-case output.

Report `blocked` if you cannot safely select or identify each case. Missing, skipped, duplicate, unexpected or mismatched IDs invalidate the run. Report the affected IDs and the reason.

For an eligible [temporary check](#temporary-regression-checks), match the exact command, inputs and assertion at every handoff in place of runner IDs. Require independent approval of the intended failure and fresh proof of the same behavior passing.

---

## One RED and one GREEN per task

A task can span several components and contain any number of units. A unit describes a behavior with one or more cases. Keep a separate expected result for each case so one failure cannot hide a missing check.

1. **Plan** the integration test titles. Use the approved plan or the caller's authorized automatic review. Otherwise review the titles with the user before coding. Include known helper behavior and regression cases.

2. **RED**. Write all planned tests together. Run affected fast checks, including applicable type checks on tests and stubs, before the load check. Type errors never count as RED.

   The independent verifier [reviews assertions](../test-standards/SKILL.md), rules out typos, missing imports and setup errors, then confirms each intended mismatch before committing once.

3. **GREEN**. Implement only the required behavior. Repeat applicable fast checks, including production type checks. Capture passing evidence for the [accepted cases](#select-exact-cases) on the final implementation before committing.
   - Load `code-standards` before editing production code to check for magic values, premature abstractions and missing constants.
   - Load `code-comment-standards` when adding a comment or docstring.
   - Load `logging-standards` when adding a log statement.

4. **REFACTOR** in a separate commit when cleanup is needed. Load `commit-standards` for the message and commit boundaries, and `code-standards` for the cleanup.

Keep both commits, all test titles, the raw failure log and the RED and GREEN results for every case.

Correct rejected tests before proceeding. Start another RED for newly discovered behavior or a confirmed repair that needs new coverage. Repair implementation failures against the accepted tests in GREEN.

---

## Temporary regression checks

For a bug that needs disproportionate setup to test permanently, follow [temporary regression checks](references/temporary-regression-checks.md). A repeatable check and independent approval replace the test commit. All planned permanent tests remain mandatory.

Keep the same three roles. Require the intended failure before implementation and the identical check passing before commit. If the failure cannot be demonstrated, hold the affected fix.

---

## Keep heavy fixtures up across red/green cycles

Keep Docker, databases, LocalStack and browser sessions running across RED and GREEN iterations. Tear them down only after the task ships.

- Restarting fixtures costs 1 to 7 minutes per iteration.
- The `pretest` and `posttest` hooks often run unnecessary `docker:clean` cycles.
- If scripts manage fixtures automatically, run the test runner directly, such as `jest` or `vitest`, while the fixtures remain active.
- Skip the `pretest:*`/`posttest:*` hooks during repeated RED and GREEN runs.

---

## Rationalizations - catch drift before it commits

If you catch yourself using any of these eight reasons to skip TDD, **stop and write the test**.

- "I'll write the test after I see what works" / "I just need to see the API shape, then I'll test"
- "this case is too simple to test first" / "this is glue code, no logic to test"
- "the test passed immediately, that's fine" / "the test is a thin wrapper, the implementation is the real check"
- "one quick manual check covers it" / "I'll add the regression test once I confirm the fix works"

See [`references/rationalizations.md`](references/rationalizations.md) for the problem with each reason and how to respond.

Every `tdd-green-coder` dispatch preloads this skill. Keeping the table separate avoids loading it on every dispatch.

Check the eight phrases during the work. Read the diagnosis only when one applies.

---

## The one verdict that is not a rationalization

**Use TDD when you can name an input that produces different behavior before and after the change.** Compare output, exit code, side effects or control flow.

- Use that input for the RED test. None of the eight reasons above justifies skipping it.

- Without such an input, there is no RED to write. A test that checks only the text you just typed will pass on its first run.

Changes that often leave behavior unchanged include comments, docstrings, renames, file moves, config or frontmatter values, reordered Markdown sections and dead code removal.

Send changes with no behavioral difference to `direct-coder`. It edits and commits without a test cycle.

All eight phrases acknowledge a behavior and put off testing it.

"Nothing to falsify" means there is no behavior change. A single input that shows a difference disproves that claim.

**Exception.** The [dispatch rules](../dispatch-and-verify-agent/SKILL.md) exclude non-code artifacts from TDD even when you can name an input that shows a difference.

---

## Manual tests

When [test-standards](../test-standards/SKILL.md) calls for manual verification, pass the observed result and its source to [proof-standards](../proof-standards/SKILL.md) for filing. Return the evidence path with the test-cycle report.
