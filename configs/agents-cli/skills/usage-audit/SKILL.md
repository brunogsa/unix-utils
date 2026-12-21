---
name: usage-audit
description: Audit Claude Code and Codex CLI cost and usage from local transcripts. Snapshot usage, compare history, settle experiments, and raise hypotheses. Use when the user asks why usage is high, hits a usage limit, or wants a usage audit.
---

# Usage Audit

Track how long the agent works on its own per user message. Also track daily spending, user messages and interruptions. See [the history guide](usage-history/README.md) for definitions.

The [history directory](usage-history/) holds snapshots, counts and experiment decisions. For the scripts, see the [helper modules](scripts/), [type checker settings](scripts/pyrightconfig.json) and [tests](scripts/tests/).

For discrepancies, trace [transcript scanning](scripts/usage_report_scan.py), [Codex totals](scripts/usage_report_codex.py) and [pricing](scripts/usage_report_core.py).

## Single-session cost report

Run the [usage reporter](scripts/claude-usage-report.py) with `scripts/claude-usage-report.py --session <sid> --json` for one Claude session's cost. Return the JSON the script produces from the transcript.

## Usage audit run order

The [configuration ledger](scripts/config-change-ledger.py) tracks harness changes. The [delivery ledger](scripts/delivered-work-ledger.py) tracks work that shipped. The [viewer builder](scripts/build-usage-viewer.py) combines the data with the [viewer template](assets/viewer-template.html).

- Run Steps 0-7 in order, even when a step seems empty. Tell the user you ignored any arguments. Step 1 determines the date range from committed snapshots.

### Step 0 - Seed the tasklist before running anything

- **Add a separate `[Reminder]` entry for each of Steps 1 through 7 before running the first script.**

  - The reminders keep each step visible if the client shortens the conversation during the backfill or interview.

### Step 1 - Find the last committed snapshot day

```bash
S=~/.claude/skills/usage-audit/scripts
cd ~/unix-utils
git ls-tree -r --name-only HEAD -- configs/agents-cli/skills/usage-audit/usage-history/snapshots/ | tail -1
```

- **Set `SINCE` to the date in that filename and `UNTIL` to yesterday.** Use this range for every later step.

  - The last committed snapshot marks the last day the user reviewed and accepted.

- **Use only committed snapshots to find the last day.**

  - An aborted run can leave an untracked snapshot that makes the range look empty.

- **When `SINCE` is already yesterday, say so and continue at Step 3.**

  - Even if all past days have snapshots, the ledger may show a config commit that no experiment covers.

### Step 2 - Backfill the missing days

```bash
$S/claude-usage-report.py --backfill --since <SINCE> > <scratchpad>/usage-report.txt 2>&1; rc=$?; echo "exit: $rc" >> <scratchpad>/usage-report.txt; tail -40 <scratchpad>/usage-report.txt; exit "$rc"
```

- **Never write your own code to combine usage records or calculate metrics.** The only extra flag this workflow uses is `--rebuild`.

- **Never snapshot the current day or bypass the script's refusal to do so.**

  - A partial day leaves out later sessions, so its usage looks low compared with a full day.

- **Run the script again with `--backfill --rebuild` whenever prices, aggregation or metric calculations change.** List the days you rebuilt in the audit.

  - Plain `--backfill` skips existing files. Without a rebuild, the old and new snapshots use different calculations.

### Step 3 - Read what changed, from the config-change ledger

```bash
$S/config-change-ledger.py --since <SINCE> --until <UNTIL>
```

- **Use `config-change-ledger.py` to read Git history.** Never type an ad hoc `git log` into chat.

  - The script runs Git as a subprocess, groups commits by day and identifies which areas they affect.

- **Suggest one reason for each commit or group of related commits.** Describe what changed, where and which key performance indicator (KPI) it could affect.

  - Snapshots show changes in usage. Commits suggest possible causes. A change can affect KPIs starting the day after the commit.

- Use the ledger and the user's confirmed intent to record which CLI each experiment affects. Older experiments without a CLI tag apply to Claude Code.

- **Manually record the date and value of changes to `model`, `advisorModel` and `effortLevel` in `settings.json`.**

  - The repo deliberately leaves those settings uncommitted, so the ledger has no evidence of those experiments.

### Step 4 - Interview the user to confirm each inferred intent

- **Ask about all the reasons you inferred in one batch.** Ask one question per candidate. Say what you think the user intended and how confident you are.

  - Asking separately makes the user return to the audit for each independent answer.

- **Record the reason the user gives**, even if you read the diff differently.

  - The diff shows what changed. Only the user can confirm why.

- **Write each confirmed intent into `./usage-history/experiments.md`** under `## Enacted`. Include the commit date and the change in usage to watch for.

  - The next audit cannot recover an intent recorded only in chat.

- **If the user calls a change incidental, record it only as a confounder.** Note how it could affect the comparison.

  - An incidental change can affect the KPIs. A note helps explain later differences without starting a new experiment.

### Step 5 - Settle the running experiments and recommend what to close

`experiments.md` lists committed changes under observation in `## Enacted` and uncommitted proposals in `## Proposed`.

- **Present every `## Enacted` entry** with the figures before and after the change and both snapshot filenames. Recommend `kept`, `reverted`, or continued observation.

  - Readers can check the verdict against those snapshots. "Worked" alone gives them nothing to verify.

- **Wait for the user's yes before archiving anything.**

  - Closing an entry ends observation. Only the user knows whether they still want to track that change.

- **Move each entry the user closes to `./usage-history/experiments-archive.md`** in the same edit that settles it.

  - Each audit reads the entire live file. Archiving keeps settled decisions out of later audits.

- **Check every `## Enacted` entry against the ledger.** Move entries without a commit to `## Proposed`.

  - Three entries stayed `running` for a week even though nobody had made the changes. The audit measured the same behavior all week.

- **Record each Step 3 config commit that has no entry.** Add it to `## Enacted` or explain why it cannot affect a KPI.

  - Unrecorded changes complicate later comparisons. The hook that blocks subagents with a missing or incorrect model shipped on 2026-07-24 but remained an open question.

### Step 6 - Build and open the viewer

```bash
$S/delivered-work-ledger.py --refresh
$S/build-usage-viewer.py --open
```

- **Refresh the delivered-work ledger before building**, and repeat any warning it prints.

  - Git history suffices to mark config changes on the chart. Rebuilding the delivered-work ledger also requires local clones of the work repos and network access for PRs.

- **Rebuild and open the viewer.** Explain it using "Reading the numbers". Keep long tables out of chat.

  - The chart shows trends alongside config commits on the day each landed.

- **Never commit the gitignored `usage-history/viewer.html`.**

  - The viewer embeds 330 KB of reproducible data from `snapshots/`. Committing it would add generated changes to every audit diff.

### Step 7 - Ask for new experiments, then offer to commit

- **Ask the user for new experiments to record before suggesting your own.**

  - The user may have tried changes that both the ledger and the interview missed.

- **Append 1-3 hypotheses of your own under `## Proposed`.** For each, explain what to change, why and what to watch for.

  - These proposals give the next audit specific changes to investigate.

- **Use web search to support each new hypothesis with current official sources.** Check Anthropic documentation, its engineering blog and recent papers.

  - Prices, model behavior and recommended practices change. An experiment based on outdated information can waste the entire time you spend tracking it.

- **Keep a hypothesis under `## Proposed` until its change is committed.**

  - Starting observation too early can make unchanged usage look like evidence that the change failed.

- **Address one `Open questions backlog` item.** Answer it with cited evidence or turn it into an experiment and specify what to measure.

  - Otherwise new hypotheses can delay the user's standing questions indefinitely.

- Commit the verified snapshot and experiment changes under the global commit rule.

  - Committing preserves the user's audit history beyond this working tree.

## Reading the numbers

Apply these rules to every figure you quote in Steps 2, 5 and 6.

- **Read consecutive days** from `./usage-history/snapshots/`. Avoid comparing two isolated files.

  - Workload alone can change daily spend. One week included days costing $49.20 and $291.57. Two isolated days can misrepresent the trend.

- **Name both days explicitly** in every comparison you state.

  - Each snapshot covers a separate day. Without dates, readers cannot reproduce a "before → after" comparison.

- **Skip any day whose `coverage` is not `"complete"`** when calculating a difference.

  - Deleted transcripts can make a day's usage look close to zero even if spending never fell.

- **Compare per-day fields directly. Never divide them.**

  - Each snapshot is exactly one day, so `cost_per_day` equals the day's total and `user_messages` is already daily.

- **Read each day's `reconciliation` block before quoting any figure from it**, and refuse to cite a day whose `status` is `drift` or `unavailable`.

  - The check compares four daily token counts with ccusage, which reads the same transcripts independently. A `drift` status means the counts disagree.

- Read Codex usage from the `codex` block. Apply its coverage and validation checks.

  - Check coverage separately for spending, user messages and skill costs. Each requires complete data from its own source.

- **Ignore `ccusage_cost_untrusted`.** Never quote it or use it to reconcile costs.

  - ccusage's bundled LiteLLM snapshot missed 4 of 5 models in use on 2026-07-27, so `--offline` priced a ~$130 day at $0.92.

- **Start by showing how much the main session and subagents each cost.** Never assume subagents cost more.

  - In the 2026-07 audit the main session accounted for 83% of spending. The "subagent-heavy" label in `/usage` counts sessions using subagents, regardless of subagent cost.

- **Check the four known cost drivers in order of impact.**

  1. Check the main model tier in `settings.json → model`.
  2. Look for long sessions in the top-session list. Check how often the client compacted their context.
  3. Check what share of assistant blocks are thinking blocks.
  4. Look for subagents launched without a fixed model and priced at Opus or Fable rates.

  - These four explained ~95% of the 2026-07 overage. Other causes may emerge.

  - Check the recorded Codex model and effort, the share of reasoning tokens and the reported agent roles. Claude skill and model settings have no effect on Codex usage.

- **Treat dollar figures as list-price estimates.** Rely on shares and rankings.

  - Subscription coverage and corporate rates change absolute costs while preserving proportions.

For a report on review skills, read [review measures](references/review-measures.md).

For a code-writing report, read [code-writing measures](references/code-writing-measures.md).

## Context: the history and the repertoire

`./usage-history/` stores daily snapshots in `snapshots/`, live experiments in `experiments.md`, settled experiments in `experiments-archive.md` and counts of shipped commits and merged PRs in `delivered-work.json`.

Each skill or agent specifies its dollar limit per run in the `cap-usd` field of its frontmatter. Read caps only through `~/unix-utils/configs/agents-cli/scripts/skill_caps.py`.

- **In Step 5, compare the cost per load in `by_skill`/`by_skill_marginal` with the `cap-usd` that `skill_caps.py` returns.** An overage can justify a new `## Proposed` entry.

  - Skip the comparison for skills without `cap-usd`.

  - A nonempty `errors` list means the cap is invalid. Print each error, skip that skill's comparison and continue with the others.

  - `audit-session` uses the same reader. Change a cap in the skill's frontmatter and never copy its value here.

Use all the completed days in the series as the baseline.

- **Read `./usage-history/README.md` before comparing snapshots.**

  - It explains how list prices, local calendar days, wall-clock hours, thinking share and transcript retention affect comparisons.

- **Treat every dollar and token figure logged before 2026-07-27 as VOID.** Never cite these figures, infer trends from them or use them in comparisons.

  - The aggregator billed each response once per content block. This inflated $130.16 to $441.44 on 2026-07-20. More thinking blocks and tool calls increased the error, distorting comparisons.

  - You can still cite `compactions`, `user_messages`, `interruptions`, `session_hours` and `thinking_blocks` from that period.

[`assets/flowchart.md`](assets/flowchart.md) illustrates the workflow for human readers. Don't load it. The steps above take precedence. Regenerate the diagram whenever the workflow changes.
