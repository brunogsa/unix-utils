
## Review-skill measures report

Run this report separately from audit Steps 0-7. It counts issues that review skills missed (escapes).

```bash
$S/claude-usage-report.py --review-measures [--change-date YYYY-MM-DD] > <scratchpad>/review-measures.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/review-measures.txt; tail -60 <scratchpad>/review-measures.txt; exit "$rc"
```

- Supply a UTC date with `--change-date` to see each skill's rates and percentiles before and after the change.

- Run the report once. Before it reads the saved data, it calls the `sync-reviews` operation of [record-learning](../../record-learning/SKILL.md).

  - If the report prints and exits with a nonzero status, it could not read a source. The message at the top lists the PRs it couldn't read.

- **Read `unavailable` as "the stores do not hold this measure", never as zero.**

  - The counts file records only escapes, issues caught without a prior completed review, merge date, earliest author date, lost flag and repository.

  - The report shows `unavailable` for style suggestions, invalid suggestions, bugs in unreviewed code, escapes caught through corrections during the session and runs without a link to a PR.

  - When available, the report uses `skill_escapes` in the counts record for per-skill escape rates and `money_usd` in the saved run for cost.

  - No script saves either key yet, so the report shows `unavailable` for both measures when it reads real data.

- **Shipped stages come from `review-stages.json` beside the counts file.** People maintain this file by hand because no script writes it yet.

  - Each object in the JSON list has a `name`, a `ship_date` and the `skills` the stage changes. The report reads ISO dates and datetimes as UTC.

  - Optional `shipped_caps` records the caps at release in the renderer's format. Optional `raises` uses `{skill: {field: {cap, measured, by_developer, own_commit, reason}}}`.

  - A missing file means no stage has shipped.

- **A fresh clone has no pointers file.** The report shows anonymous PR IDs without links to review runs.

  - Without those links, the report cannot show which runs exceeded their caps.
