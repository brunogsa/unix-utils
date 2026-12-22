# Assertion lens

A test title can promise a behavior its body never checks. Maintaining a checker for every language and framework would be costly.

The coordinator prepares the evidence once per pinned diff. Every testing reviewer judges it independently.

## Coordinator preparation

Give one worker with a fresh context the pinned test files, the shared run directory and the script instructions below. Use [dispatch-and-verify-agents](../../dispatch-and-verify-agents/SKILL.md) to assign the work and check the result.

The worker writes the script in the session scratchpad. Treat test files as text. Never import or execute repository code. For PRs, use only the trusted tools and inputs the coordinator permits.

### Worker instructions

Fit the script to the language and test framework of each changed file.

For each test body, count the assertion calls the framework uses, such as `expect`, `assert`, `should`, `toEqual`, `t.Error`, or a bare pytest `assert`.

Flag a test if any of these conditions hold.

- It contains zero assertions.

- Its only assertions check that a mock was called, such as `toHaveBeenCalled` or `assert_called_once`. For required logs, check the event and its required fields. A call count alone proves neither.

- Its only assertions compare a literal to a literal, so the code under test cannot change the result.

- Its assertions sit only inside a branch the test cannot reach, such as `if (false)`, a condition on a constant, or code after an unconditional `return`.

Run the script only on the supplied files. Save the script and its complete raw output in `<RUN_DIR>/assertion-lens.txt`.

Start the file with the script source, then record the pinned comparison, files checked, exact command, exit code and output. Return the evidence path and status to the coordinator.

## Reviewer checks

If the evidence is missing, incomplete, for another diff or records a failed run, report this check as failed. Include any saved output path. Never report a clean result when the script did not run.

Read each flagged test before reporting it. Clear the flag if a helper such as `expectValid()` makes an assertion the script missed.

Record each cleared flag and its reason in your own verdict.

## Report each finding

For each test you confirm, report one finding with all five fields.

- **Location**: `file:line` of the test declaration.

- **Test**: the test title, quoted.

- **Case**: which flagged case it matches, from the list above.

- **Lost protection**: the behavior the title promises that no assertion checks.

- **Evidence**: the path to `assertion-lens.txt`, plus the output line that flagged the test.

Choose the severity based on what the test checks.

- `Important` for a test with zero assertions, because it passes whatever the code does.

- `Recommended` for the other cases. A mock-call or constant assertion still runs the code, so a crash fails the test.
