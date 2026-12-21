# Usage History

This directory records Claude Code and Codex CLI usage in Git. Each tool has its own coverage and validation checks.

The viewer's `all` option adds comparable readings from both CLIs and counts shipped work once. It adds session hours from both tools, even when sessions overlap.

Faded bars show how much usage the viewer could price on days with missing sources or incomplete checks. Only verified days count toward spending trends and comparisons.

When the viewer cannot combine readings, the detail pane shows how complete each tool's records are.

## Codex CLI readings

- The `codex` block uses active and archived session logs (rollouts) under `CODEX_HOME` (default `~/.codex`).

- The audit checks Codex usage per response against running token totals. It checks Claude Code tokens separately with `ccusage claude daily`.

- Session hours measure elapsed time in the logs. The audit counts messages from older user events or Codex's local record of user messages. Missing local records limit those counts.

- Costs use [OpenAI standard API rates](https://developers.openai.com/api/docs/pricing) and supported recorded service tiers. Unpriced tokens make a day's spend incomplete.

- To account for all skill usage, set `USAGE_AUDIT_CODEX_SKILLS` to the path of a local manifest or pass that path with `--codex-skills`.

  List the OTLP JSON log exports in the manifest. Include the start time in the range and exclude the end time.

  ```json
  {
    "from": "2026-11-28T00:00:00-03:00",
    "until": "2026-11-30T00:00:00-03:00",
    "files": ["skill-events.json"]
  }
  ```

  Count calls by thread and turn. If a turn loaded several skills, split its priced usage equally among them. Keep the manifest and exports outside the repository.

  Outside that range, the audit has partial coverage. It uses tagged skill loads and logged shell commands that returned matching skill frontmatter.

  It counts each skill once per turn. For shell commands, it assigns usage to the skill after confirming that the command read it.

- The Codex rankings show spending the audit could calculate from the remaining records. Subagent rows also include tokens without prices and count each active subagent thread once per day.

  Skill estimates can include subagent usage, so the rankings overlap.

- Experiment entries can name `Claude Code`, `Codex CLI`, or both. Entries without a tool name apply to Claude Code. Compare each tool on its own valid days.

## What lives here

- `../scripts/claude-usage-report.py --backfill` writes one `snapshots/YYYY-MM-DD.json` file per **closed local calendar day**.

  - The filename uses the day the file **measures**. A rerun targets that same day regardless of when it runs.

  - `--backfill` skips days with existing files. `--backfill --rebuild` measures those days again.

  - If deleting old transcripts would lower a day's total on rebuild, the script keeps the committed file. It lists that day at the end of the run.

    - Without this check, `--rebuild` could replace a measured total with $0 because the transcripts are missing.

  - Rebuild whenever prices, aggregation or metric calculations change. Otherwise only new snapshots use the new calculation.

  - Reruns can differ. Resuming a session days later adds records to its original day. Older days lose all transcripts when the retention period ends.

- `experiments.md` lists each live experiment's hypothesis, the signal to watch and whether the change has a commit.

- `experiments-archive.md` records settled experiments. Consult it only when needed.

- `../scripts/delivered-work-ledger.py --refresh` writes daily shipped commits and merged PRs to `delivered-work.json`.

  - Git tracks this file because counting commits requires local clones of the work repos and counting PRs requires network access. The viewer can generate config markers at build time.

  - The ledger records the date range it measured. `build-usage-viewer.py` warns when snapshots extend past that range.

  - A local default branch behind its remote can undercount commits. The ledger warns for each repo where GitHub reports merged PRs but the clone shows no commits.

    - This is the only gap the ledger can detect without fetching all 26 repos. Otherwise an outdated checkout looks like one with no new work.

  - Use the measured range to distinguish days without deliveries from days nobody checked. Using the last delivery date would flag every quiet weekend as stale.

- `../scripts/capture-review-measures.py` writes per-PR counts to `review-counts.json`. The command `../scripts/claude-usage-report.py --review-measures` reads them.

  - The file uses IDs that hide PR details and omits URLs and titles. The gitignored `../review-pointers/` folder maps those IDs to PRs on this machine.

  - Committing counts preserves them after Claude Code prunes transcripts. Pointers stay local because they name work repos.

- `viewer.html` is **generated and gitignored**. Build it with `../scripts/build-usage-viewer.py --open`.

  - The chart shows trends across 21 metrics and marks config commits on the day they landed. Click one day for details or a second to compare.

  - **The straight-line trend and weekly medians use only days you can cite.** The chart shows every day's bar. The totals under `Citable days` show how many days qualify.

    - A day qualifies with `coverage: complete`, `reconciliation.status: ok` and at least one session. Of 56 days, **17** qualify. That excludes 24 `unretained`, 12 `drift`, 1 `partial` and 2 idle days.

    - A day whose transcripts were deleted shows `$0.00`. Including it in the average would make missing records look like a drop in spending.

  - **`Weekly medians` groups the bars into calendar weeks starting on Monday.** Each median uses only that week's citable days.

    - Workload can vary by a factor of 72 within a week. One busy day could push the weekly mean above every other day's value. The median limits its effect.

  - **`Straight-line trend` toggles a least-squares fit over the visible range.** In the weekly view, it fits the weekly medians.

    - The fit uses each bar's position, preserving the elapsed time between citable readings. A straight line can hide a reversal inside the visible range.

## The three KPIs

1. **Session time** per user message should rise. More `session_hours` relative to `user_messages` suggests the agent worked longer on its own.
2. **Money** saved shows up as lower `kpis.cost_per_day`. List-price estimates support comparisons of shares and trends more reliably than absolute costs.
3. **User messages/corrections** decline when the same work takes fewer `user_messages` and `interruptions`. Use `cost_per_user_message` to track how efficiently the agent works per message.

### Normalized metrics - is a unit of work getting cheaper?

Daily totals depend on workload. To compare efficiency, five rows in the viewer divide daily usage by a measure of **effort**.

| Row | Reads as |
|---|---|
| Cost per user message | spending per message, recorded as `kpis.cost_per_user_message` |
| Cost per session | spend per session started |
| Cost per session hour | spending for each hour of session time |
| Autonomous min / user msg | elapsed minutes per user message (KPI 1) |
| Output tokens / user msg | work produced per user message |

- The viewer calculates all five **in the page** and never saves the results in snapshots. Older snapshots already have the inputs, so you can use them without rebuilding.

  - Saving the ratio alongside its inputs would duplicate information. If you changed how to calculate the numerator, the saved ratio could go out of date.

- On idle days, each calculation would divide by `0`. The viewer returns `0` to avoid `NaN`.

  - A `NaN` would break the axis scale, the straight-line trend and the table comparing days.

- Cost metrics cover the **whole day**. The `total` equals `main_cost + subagent_cost` and includes the second model used by `/advisor`.

  - Subagents account for 2.7% to 73.1% of spending across these days. Counting only the main session could understate the cost by a factor of nearly 4.

- A typical day averages about 0.17 hours per message. Showing minutes preserves differences that disappear when the viewer rounds hours to one decimal place.

### Delivered-work metrics - did the spend produce anything?

The five effort measures alone cannot tell you whether each message cost less because the agent worked more efficiently or because you asked smaller questions.

On 2026-08-02, spending reached $8.37 per user message, the highest in the series. Output averaged 160,105 tokens per message, 9× the median.

The agent did more work per message that day. Looking at inputs alone would make it seem wasteful.

Four rows use delivery counts from `delivered-work.json`. Two show costs per delivery and two show the counts behind those costs.

| Row | Reads as |
|---|---|
| Cost per shipped commit | spend per commit that reached a default branch |
| Cost per merged PR | spend per pull request GitHub reports as merged |
| Shipped commits | daily count used to check the cost per shipped commit |
| Merged PRs | daily count used to check the cost per merged PR |

- A commit counts as **shipped** when its repo's default branch can reach it. A PR counts when it merges. Changes confined to unmerged branches do not count.

- The ledger uses the **author** date for commits and the merge date for PRs. The author date aligns commits with daily spend.

  - Using the merge date for commits could assign a week of work to a single day.

  - `git log --since/--until` prints the author date but filters by *committer* date. A rebase can put those dates weeks apart, so the script filters dates in Python.

- The five personal-environment repos (`unix-utils`, `neovim`, `tmux`, `oh-my-zsh`, `ghostty`) are excluded, along with vendored checkouts and any commit by another author.

  - The audit measures changes to your tools. Counting those changes as deliveries could make a day spent editing settings look like a day of shipped work.

- **Days without deliveries appear as bars but do not count toward delivery cost trends.** The chart treats non-citable days the same way for a different reason.

  - The viewer returns `0` for division by zero. Including that value would make days without deliveries look like the cheapest days to ship work.

- **CRITICAL: `Shipped commits` measures the repo's merge policy as much as your output.** Read `Cost per merged PR` as the primary delivered-work row.

  - A squash-merge repo collapses a whole branch into one commit on its default branch.

    - You authored 247 commits in `acme-repo` during this period. Only 23 are reachable from `origin/main`, one for each of the 23 merged PRs.

  - `acme-monitor` and `technical-refining` keep every commit separate when merging, so the ledger counts each one.

    - Merge policy alone makes a day in the integrator look about 10× as expensive per commit as a day in the other two repos.

  - Each pull request counts once regardless of merge policy, so you can compare costs per PR across repositories.

- **Commits vary in size** even within one repo. The count depends on how finely you split up the work.

  - On 2026-08-04, you shipped 30 of the series' 60 commits, mostly one-line PRD wording fixes. Shipping a large feature in one commit would count as 1.

  - If the cost per delivery looks odd, check how many deliveries went into it using the daily counts.

- The sample is small. Of 27 days you can cite, 13 contribute to `Cost per shipped commit` and 14 to `Cost per merged PR`.

### Work time per merged PR

`delivered-work.json` includes `work_time` and a `pull_requests` list showing hours of active work per merged PR. The ledger matches each transcript record to a PR using its `gitBranch` field.

From 2026-06-14 through 2026-08-08, the ledger measured **150.4 hours across 23 PRs it could match, or 6.54 hours per merged PR.**

- **Match transcripts to PRs by branch name alone.** Exclude the repository name.

  - Each ticket has its own checkout. For example, the directory is named `integrator-3311` even though the repository is `acme-repo`. The directory disappears once the PR merges.

  - The first attempt looked for the repository name in the path. It missed work on 15 of 25 branches even though the transcripts recorded that work.

  - This also excludes work on tools. Only branches with merged PRs can match. No PR starts from `master` in this config repository.

- **Sum the gaps between consecutive records to measure work time.** Exclude each gap longer than 30 minutes.

  - Measuring the full span of work across several days would count nights too. Work on `feat/acme-2947_sge-translator` spanned 140.2 hours, with 38.5 hours of active work.

  - The total changes little with the cutoff. The same series gives 51.6 hours with a 5-minute cutoff and 67.8 hours with a 60-minute cutoff.

- **Split a branch's hours between its two merged PRs.** Assigning the full time to each would count the same hours twice in the overall average.

  - For the two merged PRs from `test/acme-3283`, the ledger assigns 621.5 minutes to each. Together they account for all 1243 minutes of work.

- **Exclude PRs whose transcripts expired. Never record them as zero hours.** The transcripts for 4 of the 27 merged PRs expired.

  - `hours_per_merged_pr` divides by the 23 PRs the ledger could match. Including the other 4 would lower the average because their hours are missing.

- **When two repositories merge branches with the same name, the ledger warns and assigns no time.** Once the checkout is gone, the session's repo cannot be identified.

- `gh search prs` leaves out the source branch name. The ledger gets branch names by calling `gh pr list` for each repo in the search results.

  - Use these two measures to cross-check the effort measures. They cannot tell you when a trend changed.

## Measurement caveats (read before comparing snapshots)

- **Snapshots written before 2026-07-27 overstated cost roughly 3×.** Every figure from that period in `experiments.md` and the archive is void. Never use one even to infer a trend.

  - Claude Code writes one transcript record **per content block** with the same `message.usage` on each. Adding those records charged for the whole response once per block.

  - The script now identifies a response by `(message.id, requestId)`. The 2026-07-20 estimate fell from $441.44 to $130.16. Output tokens were 3.64× too high and cache reads 2.02×.

  - The error grew with the number of blocks per response. The experiments themselves changed how often thinking blocks and tool calls appeared, so the error distorted comparisons.

- **The fix then undercounted output until 2026-08-08. Figures from 2026-07-27 to 2026-08-07 are void too.**

  - The fix kept each response's first record, called the **anchor**. That worked for `input`, `cache_read` and `cache_creation` because their values repeated across blocks.

  - Claude Code updates `output_tokens` **cumulatively as the response streams**. The first record holds a partial count. Only the final block holds the total.

  - The script now takes the **peak** count for each billing key. On 2026-08-06, counts grew in 385 of 1,490 responses. First records gave 691,710 output tokens against the actual 1,163,896.

    - The same number of blocks per response now caused an undercount in the most expensive category. As with the earlier overcount, this created false differences between days.

  - The script charges each response to the local day of its **earliest** record because the blocks can span midnight.

    - The script checks for duplicates separately each day. Without a single date for each response, both days would count the whole response.

    - One such response on 2026-07-17 was worth 0.5% of the day's cache-write tokens.

- **Every snapshot written before the 2026-08-09 rebuild missed all `/advisor` spend, so only that rebuild is citable.** A day that never invoked `/advisor` is unaffected.

  - `/advisor` bills a **second model** alongside the session's own, and Claude Code reports its tokens only inside `usage.iterations[]` entries of `type: "advisor_message"`.

  - The top-level `message.usage` fields add up only `"message"` iterations. None of the fields the script read included the second model.

  - Days without `/advisor` showed a 0.000% difference. For weeks, the gaps on other days looked random even though they shared one cause.

  - The missing charges came from the most expensive tiers. The `advisorModel` field shows `claude-opus-4-8` on 49,414 records and `claude-opus-5` on 22,269.

  - The script collects these entries while scanning the whole file for the highest output counts. In a **subagent** transcript, the first record of a response never contains them.

    - On 2026-07-19, all 13 subagent advisor calls appeared in later blocks. For main sessions, 12 of 64 appeared in the first record.

    - Reading only the record being priced recovered all 1,541,451 main-session input tokens and missed all 1,574,019 subagent tokens. A test without subagents would miss this error.

- Each snapshot's `reconciliation` block compares four token counts with [ccusage](https://github.com/ryoppippi/ccusage), which reads the same transcripts independently.

  - `status` is `ok` when counts agree within 0.5%, `drift` when they disagree (treat the day as unverified) or `unavailable` when ccusage is missing or failed.

  - After the script used the highest `cache_read` and the `cache_write` breakdown, **all 30 days with retained transcripts showed `ok`**. All four counts differed by 0.0000%.

    - The other 26 days are `unretained` or `partial` and carry no verdict at all.

    - Only 2026-06-14 still shows `drift` from the run that measured it. Its transcripts have since expired, so nobody can repeat the check.

  - Read each day's `status` before citing any figures. Never use a day marked `drift` as evidence for or against a claim.

  - Two bugs caused all the disagreements on days with retained transcripts. Whether the script counted too much or too little helped identify each bug.

    - The script always undercounted `cache_read`. It used the first record's partial `cache_read_input_tokens` value to calculate the cost, which made the day look cheaper.

      - Using the highest count matched ccusage exactly and changed 7 days from `drift` to `ok`.

    - The script counted `cache_write` both too high and too low, by up to 2.5%. That pointed to the value it read and ruled out the same undercounting bug.

    - Some records show zero in every top-level usage field. The `cache_creation` breakdown and an `iterations` entry of type `message` still show the true usage.

      - By adding up the breakdown instead of relying on `cache_creation_input_tokens`, the script matched ccusage exactly on all 30 retained days. The last 4 changed to `ok`.

      - The same records still show 0 for `input`, `output` and `cache_read`. Both readers miss the same small amount, so comparing their counts cannot reveal the error.

    - The fix made these figures safe to cite and raised the 56-day total by $1.67 (+0.03%). Daily `cache_write` volume was 7-20 million tokens against 126-310 million for `cache_read`.

  - **The 24-34% gap on 2026-07-09 came from transcripts expiring during the rebuild. They disappeared between the initial ccusage call and the script's scan of that day.**

    - Only ccusage saw the deleted transcripts. Their cost accounted for the entire gap.

    - After the deletion, ccusage counted 342,452 input tokens and the script counted 342,450. The counts for `output` and `cache_write` matched exactly.

  - The first check flagged 10 of 43 days. In some records, the `cache_creation` counts by cache lifetime did not add up to `cache_creation_input_tokens`.

    - About 18 records in 3,000 differed in either direction, affecting up to 2.5% of daily cache writes. The script uses the billed total and the breakdown only for proportions.

  - **The script records `ccusage_cost_untrusted`. Never use it for comparisons.** On 2026-07-27, the LiteLLM price list bundled with ccusage lacked 4 of the 5 models in use.
    - `ccusage --offline` silently priced unknown models at $0, putting a ~$130 day at **$0.92**. Online checks an hour apart gave $148.67 and $122.34 for the same day.

- The script uses Anthropic LIST prices for each exact model from `MODEL_PRICES`. It estimates what each token would cost through the API.

  - The old prices by model family missed two exceptions. Sonnet 5 cost $2.00/$10.00 through 2026-08-31. Opus 5 and Opus 4.8 cost double in fast mode at $10.00/$50.00.

  - Only `usage.speed` identifies fast mode. Token counts alone would put the cost of a day in fast mode at half the actual amount.
  - Claude Pro and Max charge a flat fee for a usage quota. These per-token estimates do not predict the subscription bill.

  - Use these dollar figures to compare workloads. Only use them to estimate a bill if the session ran on an API key.
  - Subscription coverage changes the total while preserving the proportions.

- At list prices, cache writes carry the highest premium. Their only job is to store data that later calls can read cheaply.
  - Claude Code's default one-hour cache costs twice the input rate to write. A five-minute cache costs 1.25 times the input rate.
  - On 2026-07-23, `cache_write_1h` + `cache_write_5m` accounted for 40.8% of estimated spending ($642 of $1,573). This figure is **void**. It predates the 2026-07-27 fix and still needs recalculation.

  - The pricing still explains why totals can look high. If you expect output tokens to account for most costs, cache writes explain the largest gap.

- `session_hours` measures elapsed time between the first and last transcript records. It includes idle time, so treat it as an upper bound.
- **The totals include charges for thinking. Snapshots have no separate thinking token count, and these transcripts lack the information needed to calculate it.**

  - A record's `usage` object has exactly four token categories plus `service_tier`, `cache_creation`, `inference_geo`, `server_tool_use`, `iterations` and `speed`. **No key names thinking or reasoning.**

  - Of 45,042 responses with thinking blocks, only 44 report zero `output_tokens`. Claude bills thinking as part of `output_tokens`, so every cost estimate already includes it.

  - `thinking_block_share` measures **blocks**. It cannot tell you the share of tokens or spending. Transcripts strip the text, leaving just 45,279 characters across 45,042 thinking blocks.

- `user_messages` counts messages the user typed. It excludes tool results and metadata from the agent tools. Expanding slash commands may still inflate the count slightly.

- `compactions` counts `compact_boundary` records in main sessions.

- Days use the machine's **local** time zone. The script assigns each record to the local calendar day on which it occurred.

  - For a UTC-3 user who works evenings, grouping records by UTC date assigned 44.2% of priced records (5,611 of 12,693) to the wrong day.
  - Old snapshots use UTC dates, so they assign costs to the wrong side of local midnight. They also overstate costs by counting responses once per block.

- The script takes snapshots only for **closed** days. It refuses today's date because comparisons require a full day.

  - A midday sample misses later sessions and understates the day's total.

- The `coverage` field records transcript availability at measurement time as `complete`, `partial` or `unretained`.

  - `cleanupPeriodDays` defaults to 30. An `unretained` day lacks transcripts. Never interpret a low reading on that day as a drop in usage.

  - The day at the retention cutoff is always `partial`. Earlier sessions expire while later sessions from the same day remain, so the day cannot qualify as `complete`.

  - The script checks only `complete` days against ccusage. Otherwise the readers see different records and may report deleted usage as a counting error.

  - Use only `complete` days for comparisons. This excludes the boundary day.

- `--days N` prints a rolling report without writing a snapshot. Only whole closed days enter the committed record.
