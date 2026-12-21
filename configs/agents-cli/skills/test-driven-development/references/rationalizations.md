# Rationalization table - catch drift before it commits

Each row explains how a plausible engineering judgment can lead you to skip TDD.

Read the row that matches what you just thought, then write the test.

| You're about to think... | What it actually means | What to do instead |
|---|---|---|
| "I'll write the test after I see what works" | The implementation would dictate the test. | Define the contract in a failing test first. |
| "this case is too simple to test first" | Simple implementations miss corner cases. | Start with **the case that requires the most logic**. Add simple cases later. |
| "the test passed immediately, that's fine" | Check for existing behavior or a faulty test. | Break the behavior, keep assertions unchanged, confirm failure and revert. |
| "I just need to see the API shape, then I'll test" | The test would copy the prototype. | Sketch the API in the test first. |
| "this is glue code, no logic to test" | "No logic" usually means "I haven't found the edge cases yet" | Check inputs and outputs even for one-liners. |
| "one quick manual check covers it" | The check disappears at session end | Write the test or file the agreed manual proof through proof-standards. |
| "the test is a thin wrapper - the implementation is the real check" | Refactoring breaks tests that mirror implementations. | Test what callers observe. |
| "I'll add the regression test once I confirm the fix works" | Debugging alone allows regressions. | Write a failing regression test before fixing the bug. |
