---
words-budget: off
lines-budget: off
---

# Usage Audit flowchart

The [skill instructions](../SKILL.md) define the workflow. Numbered pseudo-code comments match diagram nodes.

## Glossary

- **`--backfill`** creates missing snapshots for days that have ended. Add **`--rebuild`** to refresh existing snapshots when prices, aggregation or metric calculations change.

- **`cap-usd`** sets a target limit in US dollars for one run. If a run exceeds a valid cap, consider proposing an experiment.

- **CLI** means command-line interface. Record whether each experiment affects Claude Code or Codex CLI.

- **Confounder** means an incidental change that could affect a comparison. The audit records it without opening an experiment.

- **Coverage and reconciliation** tell you whether the records are complete and the token counts agree. Both checks affect which days you can compare. Claude Code and Codex validate usage separately.

- The **delivered-work ledger** counts shipped commits and merged PRs so the viewer can show daily average costs per shipped commit and per merged PR.

- **Enacted** means someone committed the change and the audit still tracks its effects. **Proposed** means nobody has committed the change yet.

- **Four cost drivers** in order are main model tier, unusually long sessions, share of assistant blocks that are thinking blocks, and subagents launched without a fixed model.

- **KPI** means key performance indicator. It identifies the usage measure an experiment may affect.

- **`SINCE`** is the last committed snapshot day. **`UNTIL`** is yesterday.

- A **snapshot** records usage for one full calendar day after it ends. The **config-change ledger** lists commits that may explain changes in usage.

- The **watch signal** tells you what to measure during an experiment.

## Flowchart

### Overall flow

```mermaid
flowchart TD
  dateRange["Seed the tasklist and resolve the date range"]:::start
  intent["Backfill and confirm change intent"]
  viewer["Settle experiments and open the viewer"]
  proposals["Seed experiments and offer a commit"]

  dateRange -->|"Dates resolved, including when no new closed day exists"| intent
  intent -->|"Every confirmed change recorded"| viewer
  viewer -->|"Viewer open and usage findings shared"| proposals

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
```

### Seed the tasklist and resolve the date range

Continue to **Backfill and confirm change intent** on every run, even when all past days have snapshots.

```mermaid
flowchart TD

  n1(["1. Request a Claude Code or Codex usage audit"]):::start --> n2{"2. Argument supplied?"}
  n2 -->|"Yes"| n2a["2a. Tell the user the argument is ignored"]
  n2a --> n3a
  n2 -->|"No"| n3a

  subgraph n3 ["3. Step 0 · Seed reminders before running scripts so each survives compaction"]
    n3a["3a. Add an entry for Step 1 · find the last committed snapshot"]:::state
    n3b["3b. Add an entry for Step 2 · backfill through yesterday"]:::state
    n3c["3c. Add an entry for Step 3 · read the configuration ledger"]:::state
    n3d["3d. Add an entry for Step 4 · confirm inferred intents"]:::state
    n3e["3e. Add an entry for Step 5 · settle running experiments"]:::state
    n3f["3f. Add an entry for Step 6 · build and open the viewer"]:::state
    n3g["3g. Add an entry for Step 7 · ask for experiments and offer a commit"]:::state
    n3a --> n3b --> n3c --> n3d --> n3e --> n3f --> n3g
  end

  n3g --> n4["4. Step 1 · Set SINCE from the committed snapshot tail and UNTIL to yesterday"]:::hook

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

### Backfill and confirm change intent

Use the same date range throughout. Read the backfill output from the scratchpad and list any days you rebuilt.

```mermaid
flowchart TD

  n5{"5. SINCE already equals yesterday?"}
  n5 -->|"Yes"| n5a["5a. Say there are no new closed days"]
  n5 -->|"No"| n5b{"5b. Pricing or aggregation changed?"}
  n5b -->|"Yes"| n5b1["5b1. Step 2 · Run claude-usage-report.py with --backfill --rebuild"]:::hook
  n5b -->|"No"| n5b2["5b2. Step 2 · Run claude-usage-report.py with --backfill"]:::hook
  n5a --> n6["6. Step 3 · Read config-change-ledger.py for the audit range"]:::hook
  n5b1 --> n6
  n5b2 --> n6
  n6 --> n7["7. Draft intents with CLI and KPI, and record uncommitted settings changes"]
  n7 --> n8["8. Step 4 · Confirm all inferred intents in one batch with readings and confidence"]:::gate
  n8 --> n9{"9. Confirmed change remaining?"}
  n9 -->|"Yes"| n9a{"9a. Incidental change?"}
  n9a -->|"Yes"| n9a1["9a1. Save a confounder note"]:::state
  n9a -->|"No"| n9a2["9a2. Save an Enacted entry with commit day, CLI, and watch signal"]:::state
  n9a1 --> n9
  n9a2 --> n9

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

### Settle experiments and open the viewer

After recording all confirmed changes, compare consecutive eligible days and name the dates. For Codex, use the Codex block and its validation checks.

```mermaid
flowchart TD

  n10{"10. Step 5 · Enacted entry remaining?"}
  n10 -->|"Yes"| n10a["10a. Show before and after, sources, and closure recommendation"]
  n10a --> n10b{"10b. User approves closure?"}:::gate
  n10b -->|"Yes"| n10b1["10b1. Move the settled entry into the archive"]:::state
  n10b1 --> n10
  n10b -->|"No"| n10
  n10 -->|"No"| n11["11. Check every Enacted entry against the ledger and demote entries without commits"]:::state
  n11 --> n12["12. Catalogue uncovered commits or explain why they cannot affect a KPI"]:::state
  n12 --> n13["13. Compare reported skill costs to valid caps and flag overages"]
  n13 --> n14["14. Step 6 · Refresh delivered-work-ledger.py and repeat its warnings"]:::hook
  n14 --> n15["15. Run build-usage-viewer.py --open"]:::hook
  n15 --> n16["16. Start with main-session versus subagent spend, then explain the four levers"]

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

### Seed experiments and offer a commit

Git ignores the generated viewer. Offer to commit the snapshots and experiment edits.

```mermaid
flowchart TD

  n17["17. Step 7 · Ask the user for new experiments"]:::gate
  n17 --> n18["18. Add one to three Proposed hypotheses backed by official web sources"]:::state
  n18 --> n19["19. Resolve one backlog question or promote it with a watch signal"]:::state
  n19 --> n20["20. Offer to commit snapshots and experiment edits"]:::gate
  n20 --> n21{"21. User authorizes commit?"}
  n21 -->|"Yes"| n21a["21a. Commit from the main session"]:::state
  n21 -->|"No"| n22(["22. Done"])
  n21a --> n22

  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
```

## Pseudo-code

The function names describe what the agent running the audit does. This example illustrates the steps and cannot run.

```python
# 1 · Request a usage audit.
def usage_audit(arg=None):
    if arg is not None:  # 2 ·
        tell_user_argument_is_ignored()  # 2a ·

    # 3 · Step 0 · Seed all reminders before the first script.
    add_reminder("Step 1 · find the last committed snapshot")  # 3a ·
    add_reminder("Step 2 · backfill through yesterday")  # 3b ·
    add_reminder("Step 3 · read the configuration ledger")  # 3c ·
    add_reminder("Step 4 · confirm inferred intents")  # 3d ·
    add_reminder("Step 5 · settle running experiments")  # 3e ·
    add_reminder("Step 6 · build and open the viewer")  # 3f ·
    add_reminder("Step 7 · ask for experiments and offer a commit")  # 3g ·
    since, until = last_committed_snapshot_day(), yesterday()  # 4 · Step 1

    if since == until:  # 5 ·
        say_there_are_no_new_closed_days()  # 5a ·
    elif pricing_or_aggregation_changed():  # 5b ·
        rebuild_snapshots_and_name_days(since)  # 5b1 · Step 2
    else:
        backfill_closed_days_to_scratchpad_log(since)  # 5b2 · Step 2

    ledger = read_config_change_ledger(since, until)  # 6 · Step 3
    candidates = draft_intents_and_record_uncommitted_settings(ledger)  # 7 ·
    confirmed = batch_confirm_intents_with_confidence(candidates)  # 8 · Step 4
    for intent in confirmed:  # 9 ·
        if intent.incidental:  # 9a ·
            save_confounder_note(intent)  # 9a1 ·
        else:
            save_enacted_with_cli_commit_day_and_watch_signal(intent)  # 9a2 ·

    for entry in enacted_entries():  # 10 · Step 5
        present_eligible_deltas_sources_and_recommendation(entry)  # 10a ·
        if user_approves_closure(entry):  # 10b ·
            archive_settled_entry(entry)  # 10b1 ·
    demote_enacted_entries_without_commits(ledger)  # 11 ·
    catalogue_uncovered_commits(ledger)  # 12 ·
    compare_reported_skill_costs_to_valid_caps()  # 13 ·

    refresh_delivered_work_and_repeat_warnings()  # 14 · Step 6
    chart = rebuild_and_open_viewer()  # 15 ·
    explain_chart_starting_with_main_versus_subagent_cost(chart)  # 16 ·

    ask_user_for_new_experiments()  # 17 · Step 7
    save_web_backed_proposed_hypotheses(count=range(1, 4))  # 18 ·
    advance_one_backlog_question()  # 19 ·
    offer_to_commit_snapshots_and_experiment_edits()  # 20 ·
    if user_authorizes_commit():  # 21 ·
        commit_from_main_session()  # 21a ·
    return  # 22 ·
```
