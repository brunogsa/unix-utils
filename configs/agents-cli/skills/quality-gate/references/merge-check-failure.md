# Merge check failure

Read this only when a §4.1 verification check fails and the merged file cannot stand.

## What to move back

Move the merged file into `<RUN_DIR>`. Restore the leg sources and rendered metrics verdict to CWD, excluding the scout files and `intent-context.md`.

Apply the [merge exclusions](merge-review-verdicts.md#exclusions) using confirmation evidence before routing fallback findings.

When N exceeds 1, restore every run file for each repeated review leg.
- Omitting a file would lose that run's findings from the fallback verdict.

Leave `scout-leg_<ts>.md` in `<RUN_DIR>` and keep all Scout tasks pending for the next gate run.

When `<RUN_DIR>/intent-context.md` exists, include its path with the fallback sources. Give it to the colleague-PR caller so it can publish the context finding using its normal anchor and duplicate checks.

Report the fallback in `SKILL.md` §7.
