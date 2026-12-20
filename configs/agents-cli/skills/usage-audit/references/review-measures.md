
## Review-skill measures report

A separate report on the review skills' escape counts, outside the run order above. It adds no step; Steps 0-7 stay as they are.

```bash
$S/claude-usage-report.py --review-measures [--change-date YYYY-MM-DD] > <scratchpad>/review-measures.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/review-measures.txt; tail -60 <scratchpad>/review-measures.txt; exit "$rc"
```

- `--change-date` is a UTC date; with it, each skill's rates and percentiles also read before and after that date.

- The report uses the `sync-reviews` operation of [record-learning](../../record-learning/SKILL.md) through its integrated capture before reading the stores. Invoke the report once.

  - A non-zero exit after a printed report means a source could not be read. The capture message at the top names which PRs were not read.

- **Read `unavailable` as "the stores do not hold this measure", never as zero.**

  - The counts file carries only escapes, no-review-run catches, merge date, minimum author date, lost flag and repo.

  - So these all print `unavailable`: style suggestions, invalid suggestions, unreviewed-code bugs, in-session-correction escapes and unlinked runs.

  - Per-skill escape rates read the counts record's `skill_escapes` key, and a run's money reads the saved run value's `money_usd` key, when the stores hold them.

  - No writer produces either key yet, so per-skill escape rates and money still print `unavailable` from real stores.

- **Shipped stages come from `review-stages.json`**, beside the counts file, and nothing writes it yet: it is hand-maintained.

  - It is a JSON list of objects with `name`, `ship_date` (an ISO day or datetime, read as UTC) and `skills` (the review skills the stage changes).

  - Each object may add `shipped_caps` (the caps as the stage shipped them, same shape as the renderer caps) and `raises` (`{skill: {field: {cap, measured, by_developer, own_commit, reason}}}`).

  - A missing file means no stage has shipped.

- **On a fresh clone there is no pointers file**, so PRs show as opaque ids and carry no runs.

  - With no runs attached, no cap breach can show for those PRs.
