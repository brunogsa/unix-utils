
## Review-skill measures report

Run this report on review skills' escape counts separately from audit Steps 0-7.

```bash
$S/claude-usage-report.py --review-measures [--change-date YYYY-MM-DD] > <scratchpad>/review-measures.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/review-measures.txt; tail -60 <scratchpad>/review-measures.txt; exit "$rc"
```

- Supply a UTC date with `--change-date` to see each skill's rates and percentiles before and after the change.

- Run the report once. Its capture step calls the `sync-reviews` operation of [record-learning](../../record-learning/SKILL.md) before reading the stores.

  - If the report prints and exits with a nonzero status, it could not read a source. The capture message at the top lists the unread PRs.

- **Read `unavailable` as "the stores do not hold this measure", never as zero.**

  - The counts file carries only escapes, no-review-run catches, merge date, minimum author date, lost flag and repo.

  - The report shows `unavailable` for style suggestions, invalid suggestions, bugs in unreviewed code, in-session-correction escapes and unlinked runs.

  - When available, the report uses `skill_escapes` in the counts record for per-skill escape rates and `money_usd` in the saved run for cost.

  - No writer produces either key yet, so real stores yield `unavailable` for both measures.

- **Shipped stages come from `review-stages.json` beside the counts file.** People maintain this file by hand because no script writes it yet.

  - Each object in the JSON list has a `name`, a `ship_date` and the `skills` the stage changes. The report reads ISO dates and datetimes as UTC.

  - Optional `shipped_caps` records the caps at release in the renderer's format. Optional `raises` uses `{skill: {field: {cap, measured, by_developer, own_commit, reason}}}`.

  - A missing file means no stage has shipped.

- **A fresh clone has no pointers file.** The report shows opaque PR IDs without associated runs.

  - The report cannot show cap breaches for PRs without linked runs.
