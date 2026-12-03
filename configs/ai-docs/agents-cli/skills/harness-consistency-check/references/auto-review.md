# Auto review

Main reads this procedure only when `--auto` is set and the merged round is complete with findings.
An incomplete round reports the failed shards or pairs and leaves the audited files untouched.

## Get three independent verdicts

After both audit waves finish, dispatch three fresh-context `reviewer` agents in parallel using their configured model and effort.
Give each the same numbered blocking and advisory findings from the merged report, including source citations and verification receipts.
Reviewers read the cited source, work independently, and return their verdicts to main.
They leave audited files untouched and delegate no work.

Require one entry per finding ID with one of these dispositions.

- **APPLY** includes the reason, source path and line citations, the exact text to replace, and the exact replacement for each affected path.

- **SKIP** includes the reason and the evidence behind it.

## Decide and apply

For each finding, group APPLY votes by substantive edit. Equivalent wording counts as agreement only when it changes the same source text and has the same effect.
Count each judge once per finding. A missing or malformed entry contributes no vote.

**Apply an edit only when at least two distinct judges approve that same edit.**
Skip any finding below that threshold. Main has no tie-breaking vote and does not seek extra votes.

Before editing, main checks that the cited text still matches, the edit stays within the audit scope, and the approved edits can be applied together.
Skip stale or out-of-scope edits and skip both edits if they conflict. Apply identical approved edits once.

## Report and rerun

Keep the merged report and append each finding's applied or skipped decision with its reason.
Carry those decisions forward by round number so the final report includes earlier fixes and skips.
If main applied a blocking edit and fewer than five rounds have run, repeat the audit at the original scope with `--auto`.
Otherwise, return the report. If the last round includes edits, label the remaining audit counts as pre-edit counts.
