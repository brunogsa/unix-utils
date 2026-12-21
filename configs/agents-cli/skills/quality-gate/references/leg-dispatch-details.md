# Review planned tests

## Scope the compare-plan-and-tests leg

**Scope the compare-plan-and-tests leg** when you have a plan and no `--tasks`.

The main agent runs `git branch --show-current` separately, then `~/unix-utils/configs/agents-cli/scripts/get-plan-tasks-for-branch.py <plan> <branch>` with the literal branch name.
- **Non-empty output**. Pass it as the leg's `--tasks`.
- **Empty output, exit 0**. Omit `--tasks`. In §7 report `compare-plan-and-tests: every plan task (no PR entry names <branch>)`.
- **Non-zero exit**. Skip the compare-plan-and-tests leg. In §7 report `compare-plan-and-tests leg: FAIL (task scoping exited <rc>: <its stderr>)` and count it as a failure.
