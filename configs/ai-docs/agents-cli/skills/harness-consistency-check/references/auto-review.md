# Auto review

Main reads this procedure only when `--auto` is set and the merged round is complete with findings. An incomplete round reports the failed shards or pairs and leaves the audited files untouched.

Report mode (no `--auto`) runs no judge: the human reads the union report.

## Get one fresh-eyes verdict

After both audit waves merge, dispatch ONE fresh-context `reviewer` agent using its configured model and effort. Give it the numbered blocking and advisory findings from the merged report, including source citations and verification receipts.

The reviewer reads the cited source and returns its verdict to main. It writes nothing to the audited files and delegates no work.

Require one entry per finding ID with one of these dispositions.

- **APPLY** includes the reason, source path and line citations, the exact text to replace, and the exact replacement for each affected path.

- **SKIP** includes the reason and the evidence behind it. A SUBJECTIVE or FALSE finding is a SKIP.

A missing or malformed entry counts as SKIP.

## Apply

Main applies every APPLY edit without asking the human, after checking that the cited text still matches, the edit stays within the audit scope, and the edits can be applied together.

Skip stale or out-of-scope edits and skip both edits if they conflict. Apply identical edits once.

## Report and rerun

Keep the merged report and append each finding's applied or skipped decision with its reason. Carry those decisions forward by round number so the final report includes earlier fixes and skips.

If main applied a blocking edit and fewer than five rounds have run, repeat the audit at the original scope with `--auto`. Otherwise, return the report. If the last round includes edits, label the remaining audit counts as pre-edit counts.
