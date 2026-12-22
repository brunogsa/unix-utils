---
name: debug-standards
description: "USE PROACTIVELY for ANY failure - failing test, bug, regression, stack trace, flake, 'why is this broken', and before a second fix attempt. Find the root cause before proposing any fix."
user-invocable: false
instructions-budget: 14
---

# Debug Standards

Each debugging principle includes a workflow or example.

Open [`references/non-deterministic-bugs.md`](references/non-deterministic-bugs.md) when the bug does not reproduce on every run, or before trusting a `git bisect` verdict on a flaky test.

Open [`references/no-root-cause.md`](references/no-root-cause.md) when you conclude a bug has no single root cause, before you accept it as environmental, timing-dependent, or external.

## The Iron Law

- [Instruction] Reproduce the bug and explain why it happens before you call anything a fix.
  - [Why] Treating a symptom can hide the defect, introduce new bugs and waste hours testing the wrong cause.

Reproduce the bug, gather evidence and trace the data flow backward. Then propose a cause and run the smallest test that can disprove it.

## The feedback loop

Debugging starts with a command you can rerun quickly to reproduce the failure.

- [Instruction] **CRITICAL: Before considering causes, reproduce the failure. Prefer a regression test that fails for the right reason. Otherwise use a fast command the agent can run that fails consistently.**
  - [Why] A repeatable failure lets you check each hypothesis in seconds against an objective pass or fail result.

- [Example]
```ts
// Good - regression test before the fix
it("should reject login when password contains trailing whitespace", () => {
  expect(login("user", "secret ")).toThrow("Invalid credentials");
});
```

The test fails while the bug exists. After the fix, it passes and guards against regressions.

- [Example] If a failing test isn't feasible, use the first workable option below.

```
failing test → curl script → CLI + fixture file → headless-browser script
→ replay of a captured trace → throwaway harness file
→ git bisect run script → differential run (works at commit A, fails at B - diff them)
```

- [Instruction] Simplify the steps to reproduce the bug until removing any remaining part makes it disappear.
  - [Why] Fewer variables narrow the search, and the minimal reproduction can become the regression test.

## Gathering evidence

- [Instruction] If unexpected failures follow shared code edits or a merge, stash *only* the suspect files with `git stash push -- <file1> <file2>`. Rerun the check, then run `git stash pop`.
  - [Why] Testing the baseline shows which failures predate the change.

If a failure also occurs without your change, report it as a Scout and ship your change separately. Failures seen only with your change are yours to fix.

- [Instruction] When the system spans layers (CI → build → deploy, controller → use case → repo), log what enters and exits each boundary, then run once.
  - [Why] One run can identify the failing layer without a separate test for each layer.

- [Example]
```bash
# Boundary instrumentation example: tracking secret propagation
echo "=== workflow level ===";       echo "TOKEN: ${TOKEN:+SET}${TOKEN:-UNSET}"
echo "=== build script level ===";   env | grep TOKEN || echo "TOKEN not in env"
echo "=== signing script level ==="; security find-identity -v
```

The secrets reached the workflow but never reached the build script.

- [Instruction] Prefix every temporary debug log with the same run tag, such as `[DEBUG-x7q]`.
  - [Why] One grep finds every tagged line for cleanup, so temporary logs are less likely to ship.

- [Instruction] Trace an incorrect value back to its origin one stack frame at a time.
  - [Why] Guessing where to start can skip the frame where the value first goes wrong.

## Hypothesis discipline

### State and test one hypothesis

- [Instruction] List 3-5 possible causes you can disprove before testing any of them. Rank them by likelihood. Test the most likely first.
  - [Why] Listing alternatives reduces bias toward the first idea. Ranking prioritizes tests of likely causes.

- [Instruction] **State your hypothesis before changing the system to test it. Say "I believe X causes the bug because Y. I’ll test it with Z".**
  - [Why] A prediction made before the test helps distinguish a confirmed cause from a lucky change.

- [Instruction] **Make the smallest change that tests only that hypothesis.**
  - [Why] Changing several variables at once makes it hard to tell which one affected the result.

- [Instruction] If the test fails, form a *new* hypothesis before making further changes. Accept "I don't know yet" as a valid answer.
  - [Why] More changes based on a disproved theory can waste hours.

### Check yourself against reality

- [Instruction] Find a working example of the same pattern in the same codebase. Read it in full and list every difference.
  - [Why] Dismissing a difference with "That can't matter" may hide the cause.

- [Instruction] If you catch yourself saying any phrase in the table below, stop and re-evaluate before continuing.
  - [Why] These phrases excuse skipping a step and guessing at the cause.

- [Example]

| Phrase | Reality |
|---|---|
| "Quick fix for now, investigate later" | The first fix sets the pattern. Do it right the first time. |
| "Just try X and see if it works" | Without a hypothesis, you can keep guessing without learning what caused the bug. |
| "It's probably X, let me fix that" | You need evidence before you act on that guess. |
| "I don't fully understand this but this might work" | Then it might also break things you don't see. |
| "While I'm here, let me also fix Y" | One variable at a time. Y goes on the task list. |
| "One more fix attempt" (after 2 failed) | Three failures point to a wrong hypothesis or a flaw in the architecture. Escalate. |

- [Instruction] **CRITICAL: After three failed fixes, stop and escalate. State their shared premise in one sentence. Question the layer boundaries and data model as well as the code.**
  - [Why] Three failures challenge the shared premise, especially if each fix produces a new symptom.

  - [Example] Then search the web for the exact symptom, such as the error message, a stack trace fragment, the library and version, or the framework and error code.
