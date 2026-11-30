---
name: usage-audit
description: Audit Claude Code cost/health KPIs from local transcripts and run the improvement loop - snapshot, compare history, settle experiments, raise hypotheses. Use when the user asks why usage/cost is high, hits a usage limit, or wants a usage audit.
---

# Usage Audit

Deterministic KPI measurement over `~/.claude/projects` transcripts, plus a durable improvement loop. The script does all counting and pricing; the AI compares, settles experiments, and hypothesizes.

The three KPIs (defined in `./usage-history/README.md`): **session time up** (longer autonomous stretches per human touch), **money down** (`kpis.cost_per_day`), **user messages/corrections down** (`user_messages`, `interruptions`).

## The run order - Steps 0-7, every invocation, in order

- **This skill takes no arguments.** Step 1 derives the day range; if the user passes one anyway, say you are ignoring it and run the standard flow.

  - Deriving the range from committed state is what makes every run reproducible.

- **Never reorder or drop a step**, even when a step looks like it has nothing to do.

  - A long run silently skips the late steps - interview, close, viewer, new experiments - leaving a report with no loop.

### Step 0 - Seed the tasklist before running anything

- **Seed steps 1 through 7 before the first script runs**, per AGENTS.md's `[Reminder]` category.

  - A backfill runs minutes and the interview several turns, so a compaction reliably lands mid-run here.

- **Never collapse the seven into one "run the audit" entry.**

  - An umbrella entry cannot show which step was skipped - the exact failure seeding exists to catch.

### Step 1 - Find the last committed snapshot day

```bash
S=~/.claude/skills/usage-audit/scripts
cd ~/unix-utils
git ls-files configs/ai-docs/agents-cli/skills/usage-audit/usage-history/snapshots/ | tail -1
```

- **Take that filename's date as `SINCE` and yesterday as `UNTIL`**, and use that one range for every later step.

  - The committed tail is the last day the user reviewed and accepted, so the range is exactly what accumulated unseen.

- **Read the committed tail, never the newest file on disk.**

  - An aborted earlier run leaves an untracked snapshot behind, silently shrinking the range to nothing.

- **When `SINCE` is already yesterday, say so and continue at Step 3** rather than ending the run.

  - No new closed day means no new snapshot evidence, but the ledger can still show a config commit that no experiment covers.

### Step 2 - Backfill the missing days

```bash
$S/claude-usage-report.py --backfill --since <SINCE> > <scratchpad>/usage-report.txt 2>&1; echo "exit: $?"; tail -40 <scratchpad>/usage-report.txt
```

- **Never re-implement the aggregation**; `--rebuild` is the only other flag this flow uses.

- **Never snapshot the current day**, and never work around the script's refusal to.

  - A day is only immutable once it ends - a mid-day sample counts only sessions that already ran, reading low and poisoning any comparison against a closed day.

- **Re-run with `--backfill --rebuild` after any change to pricing or aggregation**, then say in the audit which days were rebuilt.

  - Plain `--backfill` skips days with an existing file, so a fix silently reaches only the uncaptured tail, splitting the series into two incomparable halves.

### Step 3 - Read what changed, from the config-change ledger

```bash
$S/config-change-ledger.py --since <SINCE> --until <UNTIL>
```

- **Read git history through `config-change-ledger.py`**, never an ad-hoc `git log` typed into chat.

  - The script gets day grouping and surface classification for free, and runs git as a subprocess.

- **Draft one candidate intent per commit or commit cluster**: the tweak, the surface it touched, and the KPI it could plausibly move.

  - A snapshot says what usage did; only commits say what caused it, and an edit landing on day D shows in the KPIs from D+1 onward.

- **Record by hand the day and value of any lever `settings.json` does not commit** - `model`, `advisorModel`, `effortLevel`.

  - The repo deliberately leaves those three uncommitted, so the ledger cannot see them and an experiment on one has no evidence.

### Step 4 - Interview the user to confirm each inferred intent

- **Ask every inferred intent in ONE batched round**, one question per candidate, each carrying your reading and how confident you are.

  - Drip-feeding one question per turn costs N waits and N context switches for answers that do not depend on each other.

- **Take the user's answer as the intent of record**, over your own reading of the diff.

  - Only the user knows what they were trying to do; a diff shows the change, never the goal.

- **Write each confirmed intent into `./usage-history/experiments.md`** under `## Enacted`, with its commit day and the signal to watch.

  - An intent confirmed in chat but never written down dies with the session, and the next audit misses it.

- **File a tweak the user calls incidental as a confounder note, never as an experiment.**

  - An unrecorded change still moves the KPIs, so naming it a confounder keeps the next delta honest without opening a pointless window.

### Step 5 - Settle the running experiments and recommend what to close

Live entries sit in `experiments.md`, split into `## Enacted` (change is in git, window open) and `## Proposed` (nothing enacted yet).

- **Present every `## Enacted` entry** with before→after numbers, both source day filenames, and a recommendation: `kept`, `reverted`, or keep watching.

  - "Worked" without numbers can't be audited later - the figures plus source days make the verdict checkable from the snapshots alone.

- **Wait for the user's yes before archiving anything.**

  - Closing an entry discards its open window, and only the user knows whether they are still watching that lever.

- **Move each entry the user closes to `./usage-history/experiments-archive.md`** in the same edit that settles it.

  - The live file reads in full every audit, so a settled entry taxes each run repeating a decision already made.

- **Verify with the ledger that every `## Enacted` entry really has a commit**, and demote it to `## Proposed` if it does not.

  - Three entries sat `running` for a week describing tweaks nobody had made, so their flat signals measured the status quo.

- **Catalogue any Step 3 config commit no entry covers** - as a new `## Enacted` entry, or a note on why it can't move a KPI.

  - An unrecorded change confounds every later delta - the model-pin deny hook shipped 2026-07-24, yet stayed logged as an open question.

### Step 6 - Build and open the viewer

```bash
$S/delivered-work-ledger.py --refresh
$S/build-usage-viewer.py --open
```

- **Refresh the delivered-work ledger before building**, and repeat any warning it prints.

  - Unlike config-commit markers, this half can't be re-derived later - it needs the work repos still cloned and network access for the PR side.

- **Rebuild the viewer, open it, and walk the user through it under "Reading the numbers"**, rather than pasting long tables into chat.

  - A human reads a time series as a shape, not as rows; the chart also marks each day's config commits under the day they landed.

- **Never commit `usage-history/viewer.html`**; it is gitignored.

  - It is 330 KB inlined from `snapshots/` and fully reproducible, so committing it would churn the diff on every audit.

### Step 7 - Ask for new experiments, then offer to commit

- **Ask the user outright for new experiments to note**, before offering any of your own.

  - The user runs tweaks the ledger can't see and the interview didn't reach - this question is their only entry point.

- **Raise 1-3 new hypotheses of your own** and append them under `## Proposed`, each with the tweak, its rationale, and the signal to watch.

  - The loop compounds only if every audit feeds the next; an audit that just reports numbers is a dead end.

- **Back each new hypothesis with web search** against current official sources (Anthropic docs/engineering blog, recent papers) - not training-data recall.

  - Pricing, model behavior, and best practices drift fast; a hypothesis built on stale recall wastes an observation window on a dead lever.

- **Keep a hypothesis under `## Proposed` until its change is committed** - never file an idea as enacted.

  - Filing an unmade change as enacted opens a window over a null period, so the flat reading looks like a settled negative result.

- **Advance one `Open questions backlog` item** - settle it with cited evidence, or promote it into an entry with a watch signal.

  - The backlog holds the user's standing questions; without a per-audit pull, fresh hypotheses crowd them out indefinitely.

- **End by offering to commit** the new snapshots plus the experiments edits - never commit without the user's ask.

  - Uncommitted history dies with the working tree, but this repertoire is the user's record, so the commit is theirs.

## Reading the numbers

Steps 2, 5, and 6 quote figures; these rules bind every one.

- **Read a run of consecutive days** from `./usage-history/snapshots/`, not two isolated files.

  - Daily spend swings hard on workload alone - $49.20 vs $291.57 within the same week - so a two-point delta measures which days you picked, not the trend.

- **Name both days explicitly** in every comparison you state.

  - The snapshots are per-day and non-overlapping, so an unnamed "before → after" is unreproducible.

- **Skip any day whose `coverage` is not `"complete"`** when computing a delta.

  - A day past the retention floor reads near-zero since its transcripts were deleted, manufacturing a drop that never happened.

- **Compare per-day fields directly and never divide** by anything.

  - Each snapshot is exactly one day, so `cost_per_day` equals the day's total and `user_messages` is already daily.

- **Read each day's `reconciliation` block before quoting any figure from it**, and refuse to cite a day whose `status` is `drift` or `unavailable`.

  - It cross-checks the day's four token buckets against ccusage, an independent reader of the same transcripts, and `drift` means the counting disagrees.

- **Ignore `ccusage_cost_untrusted`** - never quote it, never reconcile dollars against it.

  - ccusage's bundled LiteLLM snapshot missed 4 of 5 models in use on 2026-07-27, so `--offline` priced a ~$130 day at $0.92.

- **Lead with the main-vs-subagent split** - do not assume subagents dominate.

  - The 2026-07 audit reversed that hypothesis: main loop was 83% of spend. `/usage`'s "subagent-heavy" label counts sessions that USE subagents, not subagent cost.

- **Check the four known levers, in impact order**: main-model tier (`settings.json → model`), marathon sessions (top-session list, compaction count), thinking share, unpinned subagent spawns (types priced at opus/fable).

  - These four explained ~95% of the 2026-07 overage; new causes are possible, but start where the money was.

- **Treat dollars as LIST-price estimates**; shares and rankings are the reliable signal.

  - Subscription coverage and corporate rates change absolute dollars, not proportions.

## Review-skill measures report

A separate report on the review skills' escape counts, outside the run order above. It adds no step; Steps 0-7 stay as they are.

```bash
$S/claude-usage-report.py --review-measures [--change-date YYYY-MM-DD] > <scratchpad>/review-measures.txt 2>&1; echo "exit: $?"; tail -60 <scratchpad>/review-measures.txt
```

- `--change-date` is a UTC date; with it, each skill's rates and percentiles also read before and after that date.

- **The mode runs the capture first**, so every read starts from current stores.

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

## Code-writing skills report

A separate report on the skills that write code, outside the run order above. It adds no step; Steps 0-7 stay as they are.

```bash
$S/code-writing-report.py [--counts <counts-file>] > <scratchpad>/code-writing.txt 2>&1; echo "exit: $?"; tail -60 <scratchpad>/code-writing.txt
```

- **It reads the transcripts under `~/.claude/projects/*/` and the committed counts file.**

  - It prints one row per skill and mode, then each skill's 90th-percentile line.

  - A run's counts row is found by an id hashed from its transcript file name and skill.

  - A run with no row yet reads `pending`, never 0 defects.

- **Read `unavailable` as "the stores do not hold this measure", never as zero.**

  - No code yet counts a run's changed lines, so every defect rate prints `n/a`.

  - A cap prints beside a measure only when the skill's frontmatter declares it.

## Context: the history and the repertoire

Everything durable lives in `./usage-history/`: the per-day series in `snapshots/`, live experiments in `experiments.md`, settled ones in `experiments-archive.md`, the shipped-work denominator in `delivered-work.json`.

Per-skill-invocation dollar caps live in each skill's or agent's frontmatter as `cap-usd`, and `~/unix-utils/configs/ai-docs/agents-cli/scripts/skill_caps.py` is the one reader that returns them.

- **Compare `by_skill`/`by_skill_marginal` cost-per-load against the `cap-usd` that `skill_caps.py` returns during Step 5** - a skill over its cap is grounds for a new `## Proposed` entry, like any other cost signal.

  - A skill with no `cap-usd` has no cap, so compare nothing for it.

  - A skill whose `errors` list is not empty has an invalid cap: print each error, compare nothing for that skill, and go on with the others.

  - `audit-session` reads caps through the same reader - change a cap in the skill's frontmatter, never duplicate a number into this skill.

There is no single baseline file: the day series is the baseline, and any two closed days compare directly.

For scale: the 2026-07 days run roughly $20-$455 each with a median near $116, and the main loop is 54-98% of spend with a median of 81%.

- **Read `./usage-history/README.md` before comparing snapshots.**

  - It carries the caveats deciding whether a delta is real: list prices, local-day bucketing, wall-clock hours, thinking share, and the retention floor.

- **Treat every dollar/token figure logged before 2026-07-27 as VOID** - not directional, not re-citable, not usable as one end of a new delta.

  - The aggregator billed each response once per content block, inflating 2026-07-20's true $130.16 to $441.44 - the multiplier rose with thinking/tool-call density, manufacturing deltas, not cancelling them.

  - Non-cost counters from that era stay citable: `compactions`, `user_messages`, `interruptions`, `session_hours`, `thinking_blocks`.

[`assets/flowchart.md`](assets/flowchart.md) diagrams this skill's flow for the human. Don't load it - non-authoritative, the steps above win; regenerate it whenever the flow changes.
