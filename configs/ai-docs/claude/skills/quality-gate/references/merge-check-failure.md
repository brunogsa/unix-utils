# Merge check failure

Read this only when a §4.1 verification check fails and the merged file cannot stand.

## What to move back

Move the merged file into `<RUN_DIR>`, and move every source file except the scout files, and the rendered metrics verdict, back into CWD.

When N is above 1, that means every one of the N `auto-review` run files, never just one.
- Why: a restore that skips a run file loses that run's findings from the fallback verdict.

Leave `scout-leg_<ts>.md` in `<RUN_DIR>` and change no scout task: they stay pending for the next gate run.

Say so in `SKILL.md` §7.
