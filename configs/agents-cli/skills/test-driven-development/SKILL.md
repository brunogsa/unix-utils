---
name: test-driven-development
description: "Canonical red-green-refactor TDD/BDD discipline. USE when user says 'TDD this' / 'BDD that' / 'test-first' / 'test-driven' / 'red-green'."
user-invocable: false
---

# Test-Driven Development

Use this TDD/BDD cycle for plan-driven work.

**Load `test-standards` before writing the first test**. It covers titles, mock data, parametrized suites and anti-patterns. Use it to choose integration, unit, e2e or manual tests.

**Bug fixes follow the same discipline.** Start with a RED regression test that reproduces the bug.

Confirm it fails for the right reason, then fix until it goes GREEN. Load `debug-standards` for the full rule.

---

## Green baseline first

Before writing any new test, confirm the existing suite and lint already pass.

If you start with a failing suite, you can mistake an existing failure for a regression.

If the existing checks fail, follow `debug-standards` to stash the suspect files and rerun the checks. Isolate that failure before adding your own failing test.

---

## The cycle: RED → GREEN → REFACTOR, most forcing case first

1. **Design integration test titles** and review them with the user before coding.
   - You can also design tests for pure helpers you already know you need, such as normalizers, parsers and validators.
   - Design tests for other helpers when you need them. Designing them earlier forces you to choose signatures too soon.

2. **Start with the case that requires the most real logic.** Starting with trivial cases encourages an implementation that handles only those cases.

3. **RED**. Write the test and run it. Confirm that missing behavior caused the failure. Rule out typos, missing imports and setup errors.

4. **GREEN**. Implement just enough to pass. If you need a helper, write its failing test first (RED), then implement the helper (GREEN).
   - Load `code-standards` before editing production code to check for magic values, premature abstractions and missing constants.
   - Load `code-comment-standards` when adding a comment or docstring.
   - Load `logging-standards` when adding a log statement.

5. **Repeat** for the next case, building on what exists.

6. **Write the integration test bodies** once the core logic works.

7. **REFACTOR** in a separate commit. Load `commit-standards` for the message and commit boundaries, and `code-standards` for the cleanup.

For delegated tests, keep the verifier's RED commit and raw failure log with the GREEN commit. For tests you run yourself, record both commits, both test titles and why the RED run failed.

For delegated work, keep three separate worker threads per task. Follow [three-step dispatch](references/three-step-dispatch.md) for each layer and retry.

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

**Exception.** The [dispatch rules](../dispatch-and-verify-agents/SKILL.md) exclude non-code artifacts from TDD even when you can name an input that shows a difference.

---

## Manual tests

When [test-standards](../test-standards/SKILL.md) calls for manual verification, pass the observed result and its source to [proof-standards](../proof-standards/SKILL.md) for filing. Return the evidence path with the test-cycle report.
