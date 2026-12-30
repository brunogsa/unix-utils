# TAC review loop

Show one Testable Acceptance Criterion (TAC) per turn. Start with criteria that have no tests. Wait for the reviewer's verdict before showing the next.

Apply [reviewer standards](../../reviewer-standards/SKILL.md) to your assessment. The human reviewer decides each criterion.

This lets the reviewer check each judgment against the test code.

## Trace the TACs

Run `scripts/trace-tac.py <spec> <plan> --repo <checkout>` on the exact commit under review.

- Exit 0 means every TAC has at least one test.

- Exit 1 means a TAC has no test or the spec, plan or `--tac` criterion is missing. If stdout contains no JSON, show the error from stderr and stop.

- Exit 2 indicates a usage error. Fix the call and run it again.

Follow the JSON order. It puts uncovered TACs first because missing tests are the likeliest gaps, then sorts the rest by ID.

## Show one TAC

For the current TAC, show these four parts in this order.

- Quote the criterion heading and scenario from the spec or plan. Specs use level 4 for UTACs. Plans use level 5 for both UTACs and DTACs.

- Show its trace row with the PR, tasks, status and each test's `file:line` and name.

- Show each test's code from the reviewed commit using `git show <sha>:<path>`. For an uncovered TAC, show no code and say that no test file names it.

- For each test, judge whether its assertions check the behavior the TAC states or a weaker one.

  - Treat the behavior as unproven if the test runs the code without asserting that behavior.

## Wait for the verdict

End the turn by asking the reviewer to accept this TAC, reject it with a reason, or stop.

- Record each verdict before you move to the next TAC.

- On stop, end the loop. Report the verdicts so far, and list the TACs not yet shown as unreviewed.

- After a fix, re-trace only that TAC with `--tac <criterion id>`, such as `--tac UTAC-3`, before you show it again.
