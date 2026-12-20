# TAC review loop

Walk the reviewer through the Testable Acceptance Criteria one at a time, uncovered ones first. Wait for the reviewer's verdict on each before showing the next. One TAC per turn keeps each judgment small enough to check against the test code.

## Trace the TACs

Run `scripts/trace-tac.py <spec> <plan> --repo <checkout>` on the pinned source.

- Exit 0: every TAC has at least one test.

- Exit 1: at least one TAC has no test, or the spec, plan or `--tac` criterion is missing. When stdout holds no JSON, show the stderr error and stop.

- Exit 2: a usage error. Fix the call and run it again.

The JSON order is the review order. Uncovered TACs come first, then the rest by id, because a TAC with no test is the likeliest gap.

## Show one TAC

For the current TAC, show these four parts in this order.

- The TAC text: its `#### UTAC-<n>` or `#### DTAC-<n>` heading and scenario, quoted from the spec or plan.

- Its trace row: PR, tasks, status, and each test as `file:line` plus its name.

- The code of each test, read from the pinned source with `git show <sha>:<path>`. An uncovered TAC shows no code and says that no test file names it.

- Your assert judgment for each test: do its assertions check the behavior the TAC states, or only a weaker one?

- A test that runs the code but asserts nothing about that behavior counts as unproven.

## Wait for the verdict

End the turn with a question that asks for the reviewer's verdict on this TAC: accept, reject with a reason, or stop.

- Record each verdict before you move to the next TAC.

- On stop, end the loop. Report the verdicts so far, and list the TACs not yet shown as unreviewed.

- After a fix, re-trace only that TAC with `--tac <criterion id>`, such as `--tac UTAC-3`, before you show it again.
