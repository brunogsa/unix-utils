
## Review-skill measures report

For missing runs, check [transcript extraction](../scripts/review_transcript_runs.py), [run durations](../scripts/review_runs.py), [grouping](../scripts/group_runs.py) and [PR links](../scripts/review_run_links.py).

For differences across PRs, trace the [GitHub reader](../scripts/github_reader.py), [round counts](../scripts/review_rounds.py), [PR measures](../scripts/pr_catch_measures.py) and [backfill baseline](../scripts/review_baseline.py).

For unexpected counts, compare [human comments](../scripts/review_comment_catches.py), [session findings](../scripts/review_session_catches.py), [invalid suggestions](../scripts/review_store_invalid.py) and [verdict counts](../scripts/review_verdict_counts.py).

For stage decisions, see [additional findings per run](../scripts/review_run_yield.py) and [the rule for keeping a stage](../scripts/review_stage_keep_rule.py).

For display issues, compare the [stored measures](../scripts/review_measures_stores.py) with the [rendered report](../scripts/review_measures_report.py).

The [capture script](../scripts/capture-review-measures.py) collects review measurements. To rebuild older results, see the [backfill script](../scripts/backfill-review-measures.py). The [comment classifier](../scripts/comment_classifier.py) evaluates merged PR discussions.

Run this report separately from audit Steps 0-7. It counts issues that review skills missed (escapes).

```bash
$S/claude-usage-report.py --review-measures [--change-date YYYY-MM-DD] > <scratchpad>/review-measures.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/review-measures.txt; tail -60 <scratchpad>/review-measures.txt; exit "$rc"
```

- Supply a UTC date with `--change-date` to see each skill's rates and percentiles before and after the change.

- Run the report once. Before it reads the saved data, it calls the `sync-reviews` operation of [record-learning](../../../internal-skills/record-learning/SKILL.md).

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
