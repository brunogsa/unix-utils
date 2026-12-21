# Auto review

Main reads this procedure only after a complete round with `--auto` produces findings. If the round is incomplete, report the failed shards or pairs and leave audited files untouched.

Without `--auto`, the human reviews the merged report. No judge runs.

## Get one fresh-eyes verdict

After merging both waves, dispatch one fresh-context `reviewer` with its configured model and effort.

Pass the numbered blocking and advisory findings from the merged report, including source citations and evidence from the verification checks.

The reviewer reads the cited source and returns its verdict to main. It writes nothing to the audited files and delegates no work.

Require one entry per finding ID. Each entry must give one of these decisions.

- **APPLY** includes the reason, source path and line citations, the exact text to replace, and the exact replacement for each affected path.

- **SKIP** includes the reason and the evidence behind it. A SUBJECTIVE or FALSE finding is a SKIP.

A missing or malformed entry counts as SKIP.

## Apply

Main checks that the cited text still matches, the changes fit the audit scope and the edits work together. It applies every verified APPLY edit without asking the human.

Skip stale or out-of-scope edits and skip both edits if they conflict. Apply identical edits once.

## Report and rerun

Keep the merged report. Add the decision to apply or skip each finding and explain why. Include all earlier decisions in the final report, grouped by round.

If main applied a blocking edit and fewer than five rounds have run, repeat the audit at the original scope with `--auto`.

Otherwise, return the report. If the last round included edits, make clear that the remaining counts describe the files before those edits.
