# TAC review loop

Show one Testable Acceptance Criterion per turn, uncovered criteria first. Wait for the reviewer's verdict before showing the next.

This lets the reviewer check each judgment against the test code.

## Trace the TACs

Run `scripts/trace-tac.py <spec> <plan> --repo <checkout>` on the pinned source.

- Exit 0: every TAC has at least one test.

- Exit 1: at least one TAC has no test, or the spec, plan or `--tac` criterion is missing. When stdout holds no JSON, show the stderr error and stop.

- Exit 2: a usage error. Fix the call and run it again.

Follow the JSON order. It puts uncovered TACs first because missing tests are the likeliest gaps, then sorts the rest by ID.

## Show one TAC

For the current TAC, show these four parts in this order.

- The TAC text: its `#### UTAC-<n>` or `#### DTAC-<n>` heading and scenario, quoted from the spec or plan.

- Its trace row: PR, tasks, status, and each test as `file:line` plus its name.

- The code of each test, read from the pinned source with `git show <sha>:<path>`. An uncovered TAC shows no code and says that no test file names it.

- For each test, judge whether its assertions check the behavior the TAC states or a weaker one.

  - Treat the behavior as unproven if the test runs the code without asserting that behavior.

## Wait for the verdict

End the turn by asking the reviewer to accept this TAC, reject it with a reason, or stop.

- Record each verdict before you move to the next TAC.

- On stop, end the loop. Report the verdicts so far, and list the TACs not yet shown as unreviewed.

- After a fix, re-trace only that TAC with `--tac <criterion id>`, such as `--tac UTAC-3`, before you show it again.
