# Usage History

This directory records Claude Code and Codex CLI usage in Git. Each tool has its own coverage and validation checks.

The viewer's `all` option adds comparable readings from both CLIs and counts shipped work once.
Faded spending bars show the priced usage recorded on days with missing sources or incomplete checks.
Spend trends and comparisons use verified days.
Combined session hours add each tool's recorded time, including any overlap.
The detail pane shows each tool's coverage when a combined reading is unavailable.

## Codex CLI readings

- The `codex` block reads active and archived rollouts under `CODEX_HOME` (default `~/.codex`).

- Its token check compares response usage against cumulative counters. Claude Code checks its own tokens with `ccusage claude daily`.

- Session hours use the logged wall-clock span. Legacy user events or Codex's local user-message projection supply human counts. A missing projection limits those counts.

- Costs use [OpenAI standard API rates](https://developers.openai.com/api/docs/pricing) and supported recorded service tiers. Unpriced tokens make a day's spend incomplete.

- For complete skill attribution, set `USAGE_AUDIT_CODEX_SKILLS` to a local manifest path, or pass the path with `--codex-skills`. The manifest names an inclusive start, exclusive end, and OTLP JSON log exports.

  ```json
  {
    "from": "2026-11-28T00:00:00-03:00",
    "until": "2026-11-30T00:00:00-03:00",
    "files": ["skill-events.json"]
  }
  ```

  Count invocation events by thread and turn. Attribute a turn's priced usage to its recorded skills in equal shares when several were loaded. Keep the manifest and exports outside the repository.

  Outside the export interval, the audit uses tagged skill loads and recorded
  shell reads that return matching skill frontmatter. It counts each skill
  once per turn and attributes usage after a confirmed shell read. This
  source has partial coverage.

- The ranked Codex breakdowns show priced spend from retained records.
  Subagent rows include unpriced tokens and one agent-day per active
  subagent thread per day. Skill estimates can include attributed subagent
  usage, so the two breakdowns overlap.

- Experiment entries can name `Claude Code`, `Codex CLI`, or both. Entries without a tool name apply to Claude Code. Compare each tool on its own valid days.

## What lives here

- `../scripts/claude-usage-report.py --backfill` writes one `snapshots/YYYY-MM-DD.json` file per **closed local calendar day**.

  - The filename uses the day the file **measures**. A rerun targets that same day regardless of when it runs.

  - `--backfill` skips days with existing files. `--backfill --rebuild` measures those days again.

  - If a rebuild would lower a day's total after transcript pruning, the script keeps the committed file and lists the day at the end of the run.

    - Without this check, `--rebuild` could replace a measured total with $0 because the transcripts are missing.

  - Rebuild after any aggregation or pricing change. Otherwise only new snapshots use the new calculation.

  - Reruns can differ. A session resumed days later adds records to its original day. Older days lose all transcripts when retention expires.

- `experiments.md` lists each live experiment's hypothesis, the signal to watch and whether the change has a commit.

- `experiments-archive.md` records settled experiments. Consult it only when needed.

- `../scripts/delivered-work-ledger.py --refresh` writes daily shipped commits and merged PRs to `delivered-work.json`.

  - Git tracks this file because counting commits requires local clones of the work repos and counting PRs requires network access. The viewer can generate config markers at build time.

  - The ledger records the date range it measured. `build-usage-viewer.py` warns when snapshots extend past that range.

  - A local default branch behind its remote can undercount commits. The ledger warns for each repo where GitHub reports merged PRs but the clone shows no commits.

    - This is the only gap detectable without fetching all 26 repos. Otherwise a stale checkout looks like one with no new work.

  - Use the measured range to distinguish days without deliveries from days nobody checked. Using the last delivery date would flag every quiet weekend as stale.

- `../scripts/capture-review-measures.py` writes per-PR counts to `review-counts.json`. The command `../scripts/claude-usage-report.py --review-measures` reads them.

  - The file identifies PRs by opaque IDs and omits URLs and titles. The gitignored `../review-pointers/` folder maps those IDs to PRs on this machine.

  - Committing counts preserves them after Claude Code prunes transcripts. Pointers stay local because they name work repos.

- `viewer.html` is **generated and gitignored**. Build it with `../scripts/build-usage-viewer.py --open`.

  - The chart shows trends across 21 metrics and marks config commits on the day they landed. Click one day for details or a second to compare.

  - **The straight-line trend and weekly medians use only citable days.** Daily bars show every day. The totals strip shows how many days qualify under `Citable days`.

    - Citable means `coverage: complete`, `reconciliation.status: ok`, and at least one session. Of the 56 days, **17** qualify - 24 `unretained`, 12 `drift`, 1 `partial`, 2 idle.

    - A pruned day reads as `$0.00`. Including it in the average would make missing records look like a drop in spending.

  - **`Weekly medians` groups the bars into calendar weeks starting on Monday.** Each median uses only that week's citable days.

    - The median, not the mean: the workload spread inside a single week reaches 72×, so one such day would pull a weekly mean above every other day in it.

  - **`Straight-line trend` toggles a least-squares fit over the visible range.** In the weekly view, it fits the weekly medians.

    - The fit uses each bar's position, preserving the elapsed time between citable readings. A straight line can hide a reversal inside the visible range.

## The three KPIs

1. **Session time** per human touch should rise. More `session_hours` relative to `user_messages` suggests longer stretches of autonomous work.
2. **Money** saved shows up as lower `kpis.cost_per_day`. List-price estimates support comparisons of shares and trends more reliably than absolute costs.
3. **User messages/corrections** decline when the same work takes fewer `user_messages` and `interruptions`. Use `cost_per_user_message` to track efficiency per human touch.

### Normalized metrics - is a unit of work getting cheaper?

Daily totals depend on workload. To compare efficiency, five rows in the viewer divide daily usage by a measure of **effort**.

| Row | Reads as |
|---|---|
| Cost per user message | spend per human touch - the stored `kpis.cost_per_user_message` |
| Cost per session | spend per session started |
| Cost per session hour | burn rate while working |
| Autonomous min / user msg | KPI 1 directly: wall-clock earned per human touch |
| Output tokens / user msg | work produced per human touch |

- All five are derived **in the page**, never stored in a snapshot. Every input already ships, so they read correctly on days measured before they existed - no rebuild.

  - Storing a quotient of two fields the snapshot already carries would give the same number two homes, and only one of them gets fixed when the numerator's definition changes.

- Each divides by a count that is `0` on an idle day, and each returns `0` there rather than `NaN`.

  - A `NaN` would invalidate the axis scale, the straight-line trend and the delta table.

- Cost metrics cover the **whole day**. The `total` equals `main_cost + subagent_cost` and includes the second model used by `/advisor`.

  - Worth stating because the split is wide - the subagent share of cost ranges from 2.7% to 73.1% across the series, so a main-only figure would understate some days nearly 4×.

- Reported in minutes rather than hours because a typical day sits near 0.17 h/msg, where one decimal collapses the whole series into one bucket.

### Delivered-work metrics - did the spend produce anything?

The five effort measures cannot distinguish "cheaper per message" from "I asked smaller questions".

2026-08-02 is the proof: $8.37 per user message, the worst in the series, on 160,105 output tokens per message - 9× the median.

That day was dense, not wasteful, and no input-side denominator can say so.

Four rows use delivery counts from `delivered-work.json`. Two show costs per delivery and two show the counts behind those costs.

| Row | Reads as |
|---|---|
| Cost per shipped commit | spend per commit that reached a default branch |
| Cost per merged PR | spend per pull request GitHub reports as merged |
| Shipped commits | the raw daily count, so the denominator is auditable |
| Merged PRs | the same, for the PR side |

- A commit counts as **shipped** when its repo's default branch can reach it. A PR counts when it merges. Changes confined to unmerged branches do not count.

- The ledger uses the **author** date for commits and the merge date for PRs. The author date aligns commits with daily spend.

  - Using the merge date for commits could assign a week of work to a single day.

  - `git log --since/--until` filters on the *committer* date while printing the author date, so the window is applied in Python instead. A rebase moves those two dates weeks apart.

- The five personal-environment repos (`unix-utils`, `neovim`, `tmux`, `oh-my-zsh`, `ghostty`) are excluded, along with vendored checkouts and any commit by another author.

  - Editing your own tooling is the activity being measured. Counting it would let a day of config churn read as a day of shipped output.

- **Days without deliveries appear as bars but do not count toward delivery cost trends.** The chart treats non-citable days the same way for a different reason.

  - The viewer returns `0` for division by zero. Including that value would make days without deliveries look like the cheapest days to ship work.

- **CRITICAL: `Shipped commits` measures the repo's merge policy as much as your output.** Read `Cost per merged PR` as the primary delivered-work row.

  - A squash-merge repo collapses a whole branch into one commit on its default branch.

    - `acme-repo` has 247 of your commits authored in the window, but only 23 reachable from `origin/main` - one per merged PR, and it has exactly 23.

  - `acme-monitor` and `technical-refining` lose nothing to squashing, so their commits count individually.

    - A day spent in the integrator therefore looks ~10× costlier per commit than a day in the other two, on merge policy alone.

  - A pull request is one unit no matter how a repo merges, which is what makes the PR row comparable across them.

- **A commit is not a fixed unit of work** even inside one repo, so the count tracks commit granularity too.

  - 2026-08-04 alone carries 30 of the series' 60 commits, most of them one-line PRD wording fixes. A day that ships one large feature commit scores 1 against it.

  - The raw-count rows exist so a suspicious quotient can be traced back to its denominator rather than trusted.

- Expect a thin sample: of the 27 citable days, 13 feed `Cost per shipped commit` and 14 feed `Cost per merged PR`.

### Work time per merged PR

`delivered-work.json` also carries `work_time` and a `pull_requests` list: how many hours of attended work each merged PR took, joined through the `gitBranch` field every transcript record carries.

Measured over 2026-06-14..2026-08-08: **150.4 hours across 23 attributable PRs, or 6.54 hours per merged PR.**

- **Use only the branch name as the join key.** Exclude the repository name.

  - Each ticket is worked in its own checkout (`integrator-3311`, not `acme-repo`), and that directory is deleted once the PR merges.

  - The first probe matched the repository name as a path segment and read 15 of 25 branches as untouched. The data was there the whole time.

  - This also filters out tooling work. Only branches with merged PRs can match, and no PR uses `master` in this config repo as its head ref.

- **Sum the gaps between consecutive records to measure work time.** Exclude each gap longer than 30 minutes.

  - A branch is picked up over several sittings across days, so its span would bill the nights between them: `feat/acme-2947_sge-translator` spans 140.2 hours and holds 38.5 hours of attention.

  - The cap barely moves the total: the same series reads 51.6h at a 5-minute cap and 67.8h at 60 minutes. The number is not an artifact of where the cap sits.

- **Split a branch's hours between its two merged PRs.** Assigning the full time to each would count the same hours twice in the overall average.

  - `test/acme-3283` backs two merged PRs and reports 621.5 minutes on each, summing to the 1243 minutes actually spent.

- **A PR whose transcripts aged out is excluded, not read as zero hours.** 4 of the 27 merged PRs fall outside transcript retention.

  - `hours_per_merged_pr` divides by the 23 attributable PRs only: those 4 cost real hours nobody can read, so counting them would understate the true figure.

- **When two repositories merge branches with the same name, the ledger warns and assigns no time.** Once the checkout is gone, the session's repo cannot be identified.

- `gh search prs` omits the head ref. The ledger gets branch names by calling `gh pr list` for each repo in the search results.

  - Use these two measures to cross-check the effort measures. They cannot tell you when a trend changed.

## Measurement caveats (read before comparing snapshots)

- **Snapshots written before 2026-07-27 overstated cost roughly 3×.** Every figure in `experiments.md` and the archive from that era is void, not directional.

  - Claude Code writes one transcript record **per content block** and stamps the identical `message.usage` on each, so summing records billed a response once per block.

  - The script now keys on `(message.id, requestId)`. 2026-07-20 fell from $441.44 to $130.16; output tokens were inflated 3.64× and cache reads 2.02×.

  - This mattered more than a flat bias: the multiplier *is* the blocks-per-response count, so it tracked thinking and tool-call density - two of the levers being tuned.

- **That correction then under-billed output until 2026-08-08, so figures from 2026-07-27 to 2026-08-07 are void too.**

  - Dedup kept the **anchor** record. `input`, `cache_read` and `cache_creation` repeat identically on every block, so the anchor is right for those three.

  - `output_tokens` is written **cumulatively as the response streams**, so the anchor holds a partial count and only the final block holds the total.

  - The script now takes the per-billing-key **peak**. On 2026-08-06, 385 of 1,490 responses were growing; the anchor summed 691,710 output tokens against a true 1,163,896.

    - Same blocks-per-response multiplier as the over-billing bug, opposite sign, and on the priciest bucket - so it manufactured deltas rather than cancelling out of them.

  - A response is charged to the local day of its **earliest** record, because those blocks are written over a real interval and can straddle midnight.

    - The dedup set is per-day, so without that anchor both days saw an unseen key and billed the response in full.

    - One such response on 2026-07-17 was worth 0.5% of the day's cache-write tokens.

- **Every snapshot written before the 2026-08-09 rebuild missed all `/advisor` spend, so only that rebuild is citable.** A day that never invoked `/advisor` is unaffected.

  - `/advisor` bills a **second model** alongside the session's own, and Claude Code reports its tokens only inside `usage.iterations[]` entries of `type: "advisor_message"`.

  - The top-level `message.usage` fields sum the `"message"` iterations alone, so that second model was structurally invisible to every field the script read.

  - It hid for weeks because a day that never invoked `/advisor` reconciles at 0.000%, making the affected days read as noise rather than as one cause.

  - The invisible spend sat in the priciest tiers: across the corpus `advisorModel` reads `claude-opus-4-8` on 49,414 records and `claude-opus-5` on 22,269.

  - These entries are read from the same whole-file pre-pass as the output-token peak, not from the record being priced, because a **subagent** transcript never carries them on the anchor.

    - On 2026-07-19 all 13 subagent advisor calls sat on a later block, against 12 of 64 main-session ones on the anchor.

    - So a fix that read the record being priced recovered main sessions' 1,541,451 input tokens and none of the subagents' 1,574,019 - a half-repair that looks complete on a main-only day.

- Every snapshot carries a `reconciliation` block cross-checking its four token buckets against [ccusage](https://github.com/ryoppippi/ccusage), an independent reader of the same transcripts.

  - `status` is `ok` (within 0.5%), `drift` (counting disagrees - treat the day as unverified), or `unavailable` (ccusage not installed or failed).

  - After the peak-`cache_read` and breakdown-`cache_write` fixes **every one of the 30 retained days reads `ok`**, all four buckets at 0.0000%.

    - The other 26 days are `unretained` or `partial` and carry no verdict at all.

    - 2026-06-14 is the lone `drift`, and that is the verdict of the run that measured it. Its transcripts are since pruned, so that day can never be re-checked either way.

  - Read a day's `status` before citing any figure from it; a `drift` day is not evidence in either direction.

  - Two real defects produced every drift the retained window ever showed, and the sign of each gave it away.

    - `cache_read` drifted one way only, always negative, because the anchor record of a response carries a partial `cache_read_input_tokens` and pricing it under-billed the day.

      - Billing the peak block instead matches ccusage to the token and flipped 7 days from `drift` to `ok`.

    - `cache_write` drifted in BOTH directions, up to 2.5%, which ruled out that same under-billing class and pointed at the value read rather than the records counted.

    - The cause: a minority of records zero every flat usage field while the `cache_creation` breakdown keeps the real figure, alongside an `iterations` entry of type `message` holding the true usage.

      - Summing the breakdown rather than trusting `cache_creation_input_tokens` reconciles all 30 retained days exactly, and flipped the last 4 to `ok`.

      - Those same records still report 0 `input`, `output`, and `cache_read`, and neither this script nor ccusage recovers them, so both readers share one identical small under-count that reconciliation cannot see.

    - That correction moved the 56-day total by $1.67 (+0.03%) - it buys citability, not dollars, because `cache_write` runs 7-20M tokens a day against `cache_read`'s 126-310M.

  - **The former 24-34% outlier on 2026-07-09 was never a counting bug: the retention prune ran mid-rebuild, between the one ccusage priming call and that day's scan.**

    - ccusage answered from the pre-prune corpus and the script from the post-prune one, so the gap was exactly the spend in the transcripts deleted in between.

    - Re-running ccusage after the prune returned 342,452 input tokens against the script's 342,450, and matched `output` and `cache_write` to the token.

  - It has already earned its keep: on its first run it flagged 10 of 43 days, from records whose `cache_creation` TTL split disagrees with the `cache_creation_input_tokens` total it splits.

    - Roughly 18 records in 3,000, in both directions, worth up to 2.5% of a day's cache-write tokens. The billed total now wins and the split is used only as a ratio.

  - **`ccusage_cost_untrusted` is recorded but never compared against.** ccusage prices from a bundled LiteLLM snapshot that on 2026-07-27 was missing 4 of the 5 models in use.
    - `ccusage --offline` priced a ~$130 day at **$0.92** with no warning, because an unknown model costs $0; with network it returned $148.67 and $122.34 for that same day an hour apart.

- Dollars are Anthropic LIST prices from the script's `MODEL_PRICES` table, keyed by exact model, computed as if every token were billed pay-per-token on the API.

  - Two per-model adjustments the old family-level table missed: Sonnet 5 bills $2.00/$10.00 through 2026-08-31, and fast-mode Opus 5 / Opus 4.8 bill double at $10.00/$50.00.

  - Fast mode is invisible in token counts - only `usage.speed` reveals it, so a fast-mode day would otherwise read at half its true cost.
  - On a Claude subscription (Pro/Max), none of it is a real bill - the subscription is a flat fee against a usage quota, not per-token billing.

  - Treat every dollar figure here as a workload-shape proxy, not a bill estimate, unless the session actually ran on an API key.
  - Subscription coverage changes absolutes, not proportions.

- Within that list-price model, cache-write tokens carry the steepest premium yet do no "real work" beyond seeding the cache other calls then read cheaply.
  - Premium rates: input rate x2 at the 1h TTL Claude Code defaults to, x1.25 at 5m.
  - A 2026-07-23 breakdown put `cache_write_1h` + `cache_write_5m` at 40.8% of the modeled bill ($642 of $1,573) - **void**, measured before the 2026-07-27 dedup fix and not yet re-derived.

  - The mechanism still holds even though the figure does not: cache writes are the biggest reason a dollar total looks "too high" against intuition built from output-token-dominated pricing.

- `session_hours` measures elapsed time between the first and last transcript records. It includes idle time, so treat it as an upper bound.
- **Thinking spend is billed and counted, but no token-level thinking figure exists - not in the snapshots, and not derivable from these transcripts.**

  - A record's `usage` object carries exactly four token buckets plus `service_tier`, `cache_creation`, `inference_geo`, `server_tool_use`, `iterations`, and `speed`. **No key names thinking or reasoning.**

  - Responses carrying a thinking block report `output_tokens` normally - 44 of 45,042 report zero - so thinking is billed inside `output_tokens` and is already in every dollar figure here.

  - `thinking_block_share` counts **blocks**, not tokens, and cannot stand in for a cost share: transcripts persist thinking blocks with the text stripped, 45,042 of them carrying 45,279 characters between them.

- `user_messages` counts typed human turns. It excludes tool results and harness metadata. Slash-command expansions may still inflate the count slightly.
- `compactions` counts `compact_boundary` records in main sessions.

- Days use the machine's **local** time zone. The script assigns each record to the local calendar day on which it occurred.

  - This matters: bucketing on the raw UTC timestamp misfiled 44.2% of priced records (5,611 of 12,693) for a UTC-3 user who works evenings.
  - The old snapshots carry the UTC numbers, so their per-day dollars are misfiled across midnight as well as inflated by the block bug.

- The script takes snapshots only for **closed** days. It refuses today's date because comparisons require a full day.

  - A midday sample misses later sessions and understates the day's total.

- The `coverage` field records transcript availability at measurement time as `complete`, `partial` or `unretained`.

  - `cleanupPeriodDays` defaults to 30. An `unretained` day lacks transcripts. Never interpret a low reading on that day as a drop in usage.

  - The day at the retention boundary is always `partial`. It cannot qualify as `complete` because pruning removes earlier sessions and leaves later ones from the same day.

  - The script checks only `complete` days against ccusage. Otherwise the readers see different records and may report deleted usage as a counting error.

  - Use only `complete` days for comparisons. This excludes the boundary day.

- `--days N` prints a rolling report without writing a snapshot. Only whole closed days enter the committed record.
