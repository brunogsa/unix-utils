# More invocation examples

Open this only when a case falls outside the inline usage in `SKILL.md`.

## Invocations by situation

- `/quality-gate` discovers both documents in the current directory and asks how to apply findings. The recommended choice is auto-solve.

- `/quality-gate --spec spec_cart.md --plan plan_cart.md --auto` selects both files explicitly and auto-solves.

- `/quality-gate --spec none --plan plan_cart.md --auto` checks the plan's tests with no spec.

- `/quality-gate --tasks 1,2 --base-ref abc1234 --auto --report-only` applies missing planned tests for tasks 1 and 2. The other findings stay in the verdict.
