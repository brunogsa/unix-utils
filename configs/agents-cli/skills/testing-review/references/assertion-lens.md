# Assertion lens

A test title can promise a behavior its body never checks. A fixed checker for every language and framework is costly to build and maintain. Instead, a fresh-context worker writes a throwaway script for the changed test files, runs it, and reports what it flags.

## Dispatch the worker

Give one fresh-context worker the PR's changed test files, the verdict directory, and this file. Use [dispatch-and-verify-agents](../../dispatch-and-verify-agents/SKILL.md) for the dispatch and for checking its result.

The worker writes the script in the session scratchpad, never in the repo or CWD. A script committed to the repo would become an unowned checker that nobody maintains.

## Write and run the script

Fit the script to the language and test framework of each changed file. For each test body, count the assertion calls the framework uses, such as `expect`, `assert`, `should`, `toEqual`, `t.Error`, or a bare pytest `assert`.

Flag each test that matches one of these cases:

- It contains zero assertions.

- Its only assertions check that a mock was called, such as `toHaveBeenCalled` or `assert_called_once`.

- Its only assertions compare a literal to a literal, so the code under test cannot change the result.

- Its assertions sit only inside a branch the test cannot reach, such as `if (false)`, a condition on a constant, or code after an unconditional `return`.

Run the script on the changed test files only. Save the script and its complete raw output as `assertion-lens.txt`, next to the verdict. The file starts with the script source, then the exact command, its exit code, and its output.

## Check each suspect by reading it

Read each flagged test before reporting it. A helper the script did not recognize as an assertion, such as a custom `expectValid()`, clears the flag. Report each cleared flag in the evidence file with its reason, so the script's miss stays visible.

## Report each finding

Report each confirmed suspect as one finding with these fields:

- **Location**: `file:line` of the test declaration.

- **Test**: the test title, quoted.

- **Case**: which flagged case it matches, from the list above.

- **Lost protection**: the behavior the title promises that no assertion checks.

- **Evidence**: the path to `assertion-lens.txt`, plus the output line that flagged the test.

Use these severities:

- `Important` for a test with zero assertions, because it passes whatever the code does.

- `Recommended` for the other cases. A mock-call or constant assertion still runs the code, so a crash fails the test.

When the script fails to run, report the leg as failed with the saved output. Never report the lens as clean when the script did not run.
