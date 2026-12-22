---
name: debug-standards
description: "Use for any failure, including a failing test, bug, regression, stack trace, flake or 'why is this broken?', and before a second fix attempt. Identify the cause before proposing a fix."
user-invocable: false
instructions-budget: 14
---

# Debug standards

For intermittent failures, read [Non-deterministic bugs](references/non-deterministic-bugs.md) before relying on a single run or a `git bisect` result.

If you find no single cause or suspect timing, the environment or an external system, read [When there's no single root cause](references/no-root-cause.md).

## Reproduce the failure

- [Instruction] **CRITICAL: Reproduce the failure before considering causes. Prefer a regression test that fails for the expected reason. Otherwise use the fastest reliable check you can repeat.**
  - [Why] Running the same check after each change shows whether the failure persists.

  - [Example] This test catches a login function that silently trims passwords.

```ts
it("rejects a trailing space added to the correct password", () => {
  expect(login("user", "secret ")).toThrow("Invalid credentials");
});
```

  - [Example] Alternatives include a curl request, a CLI fixture, a browser script, a trace replay, a temporary harness, `git bisect run` or comparing two commits.

- [Instruction] Remove steps and inputs until removing one more makes the failure disappear.
  - [Why] A minimal reproduction narrows the search and can become the regression test.

## Trace the cause

AI!: The line below should be an instruction? Random proses between instructions feels weird to a *standards skill

- [Instruction] Trace the incorrect result backward through the data flow until you find where it first diverges from the expected result.
  - [Why] The code that reports the failure may be several calls away from the defect.

- [Instruction] Explain how the defect causes the failure before proposing a fix.
  - [Why] A change that hides the symptom can leave the defect in place.

- [Instruction] If unexpected failures follow shared code edits or a merge, stash *only* the suspect files with `git stash push -- <file1> <file2>`. Rerun the check, then run `git stash pop`.
  - [Why] Testing the baseline shows which failures predate the change.

If a failure also occurs without your change, report it as a Scout and ship your change separately. Failures seen only with your change are yours to fix.

- [Instruction] When a failure spans layers, record what enters and leaves each boundary in one run. Keep secrets out of the logs.
  - [Why] Comparing adjacent observations shows where the data changed or disappeared.

  - [Example] The same check runs in the workflow, build and signing scripts. A present token in the workflow and an absent token in the build point to the handoff.

```bash
token_state=${TOKEN:+present}
printf 'TOKEN %s\n' "${token_state:-absent}"
```

## Test one hypothesis at a time

- [Instruction] List 2 to 4 causes you can disprove. Rank them by likelihood and test the most likely first.
  - [Why] Considering alternatives helps you spot evidence against your first guess.

- [Instruction] State your hypothesis, test and prediction before changing the system.
  - [Why] A prediction lets you distinguish a confirmed cause from a lucky change.

  - [Example] "I think the build loses the token because the workflow never exports it. I'll check both scripts. Only the workflow should report it present."

- [Instruction] Make the smallest change that tests only that hypothesis.
  - [Why] If several variables change, you cannot tell which one affected the result.

- [Instruction] If the evidence contradicts your hypothesis, form a new one before changing anything else.
  - [Why] Another change based on a disproved cause wastes time. The cause can remain unknown while you gather evidence.

- [Instruction] Find a working example of the same pattern in the codebase. Read it in full and list every difference.
  - [Why] A difference that looks incidental may explain the failure.

AI!: Not sure the rationalization table below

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


AI!: The example below is an instruction hidden

- [Instruction] **CRITICAL: After three failed fixes, stop and escalate. State their shared premise in one sentence. Question the layer boundaries and data model as well as the code.**
  - [Why] Three failures challenge the shared premise, especially if each fix produces a new symptom.

  - [Example] Then search the web for the exact symptom, such as the error message, a stack trace fragment, the library and version, or the framework and error code.
