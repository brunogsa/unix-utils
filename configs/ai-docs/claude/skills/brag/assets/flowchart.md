---
# performance-check budget override, not part of the diagram itself.
# This file renders one flow twice - once as pseudo-code, once as a diagram - so
# its size is fixed by the skill's step count, and trimming to the bundled default
# would drop steps from the flow audit or drop a whole rendering.
# Parked in assets/ and never loaded by the model, so its words and lines cost no context.
words-budget: 2048
lines-budget: 256
---

# brag - flow overview

Human-facing overview for auditing the flow at a glance. Non-authoritative - the numbered steps in [`../SKILL.md`](../SKILL.md) win on any conflict. Regenerate this file whenever the skill's flow changes.

Two renderings of the same flow, kept cross-checkable on purpose. The `# N` comments in the pseudo-code are the diagram's node ids, so an id with no matching comment is drift.

## Pseudo-code

Python-shaped for readability only; nothing here runs, and the function names stand for steps this skill performs, not real APIs.

```python
# 1 · Entry: the user says "brag ..." / "log this" / "add win" / "brag from calendar ...".
def brag(user_input):
    # 2 · Which input format? Formats 1-3 (raw dump, full STAR, freeform) log
    #     ONE entry; Format 4 (calendar review) is the weekly ritual.
    if not user_input.is_calendar_review:                  # 2
        return single_entry(user_input)                    # 2a-2d
    return calendar_review(user_input)                     # 3 onward


def single_entry(user_input):
    # 2a · Workflow step 1 - read ~/brag/brag.md to reuse existing tags.
    tags = read("~/brag/brag.md").tags                     # 2a
    # 2b · Workflow step 2 - extract whatever STAR components are present.
    star = parse_star(user_input)                          # 2b
    if star.has_missing_or_vague_parts:                    # 2c
        # 2c1 · Workflow step 3 - ALL missing questions in ONE message (result
        #       vague, task vs action blurred, situation missing, scope
        #       unclear). The user waits here; never guess a result.
        star = ask_user(star.missing_questions)            # 2c1
    # 2d · Workflow step 4 - write straight to ~/brag/brag.md under the right
    #      year/month, newest first. The user reviews it in the Edit approval.
    write_entry("~/brag/brag.md", star, tags)              # 2d


def calendar_review(user_input):
    # 3 · Step 1 - no range given means the current week, Monday to Friday.
    #     A repo, org, Linear view or Drive folder in the invocation narrows
    #     that source.
    start, end = user_input.range or current_week()        # 3
    # 4 · Step 1 - Path A first: the Google Calendar MCP.
    try:
        events = try_gcal_mcp(start, end)                  # 4
        # 4a · list_events (end date + 1 day, exclusive) saved to
        #      <scratchpad>/brag-gcal.json, then parse_gcal_mcp.py.
        events = run_parse_gcal_mcp(events, start, end)    # 4a
    except McpFailedOrUnavailable:
        # 4b · Path B - ICS fallback from ~/brag/calendar.ical.zip.
        if not exists("~/brag/calendar.ical.zip"):         # 4b
            # 4b1 · Tell the user the zip is absent and stop.
            return stop("calendar.ical.zip is absent")     # 4b1
        # 4b2 · Unzip to <scratchpad>/brag-cal/, run parse_ics.py
        #       (end date + 1 day, exclusive).
        events = run_parse_ics(unzip_calendar(), start, end)   # 4b2
    # 5 · Step 1 - both scripts keep accepted events only, drop all-day
    #     events, resolve overlaps, carry [OO]/[FT] prefixes. Show the total
    #     event count and the date range.
    show_count_and_range(events)                           # 5

    # 6 · Step 1.2 - right after step 1, ONE message dispatches four
    #     background subagents, each following references/work-sources.md
    #     and writing <scratchpad>/brag-sources/<source>.md (or returning why
    #     its source was unavailable). They run while the user validates.
    slack = dispatch_background("slack")                   # 6a
    tracker = dispatch_background("linear-or-jira")        # 6b
    github = dispatch_background("github")                 # 6c
    drive = dispatch_background("google-drive")            # 6d - Docs, Sheets, Slides

    # 7 · Step 1.5 - per-day numbered tables of ALL non-OO events, day totals,
    #     week grand total.
    show_per_day_tables(events)                            # 7
    while True:
        # 8 · The user waits-and-confirms here, before any clustering.
        reply = ask_user("data looks correct?")            # 8
        if reply.confirms:
            break
        # 8a · Drop stale events (restore decremented time to overlapping
        #      events), add missing ones, fix durations, then re-display.
        events = apply_user_corrections(events, reply)     # 8a
        show_per_day_tables(events)                        # 8a

    # 9 · Step 1.2 - wait for all four subagents before step 2. Any
    #     unavailable or partial source goes at the top of step 2's summary.
    leads = wait_for_all(slack, tracker, github, drive)           # 9

    # 10 · Step 2 - drop [OO] events; cluster [FT] events by content, unless
    #      one overlaps a non-FT event (then drop it, it was a placeholder).
    #      Base clusters adapt to the data.
    clusters = cluster_by_theme(events)                    # 10
    # 11 · Step 2 - short numbered summary: name (2-3 examples), event count,
    #      hours, % of week, lead count, Total row. Leads attach to the
    #      cluster they match; the rest form a last "Off-calendar work"
    #      cluster with no hours. No full event tables yet.
    show_cluster_summary(clusters, leads)                  # 11

    entries = []
    i = 0
    while True:
        # 12 · Step 3 - one cluster at a time: full event table, then its
        #      source leads with links and the user's role, candidate-entry
        #      questions for leads the user authored or decided, then ask
        #      "Anything worth logging from these?". NEVER show the next
        #      cluster until the user says to proceed.
        reply = ask_user(show_cluster(clusters[i]))        # 12
        match reply.kind:                                  # 13
            case "describe":
                # 13a · STAR follow-ups, same gap-filling as the single
                #       entry flow. Open the artifact before citing it and
                #       re-read every number at its source.
                entries.append(ask_star_followups(reply))  # 13a
            case "combine" | "move" | "split":
                # 13b · Adjust the grouping, then re-show this cluster.
                clusters = adjust_grouping(clusters, reply)    # 13b
                continue                                   # back to 12
            case "skip" | "next":
                pass
        i += 1
        if i == len(clusters):                             # 14
            break

    # 15 · Step 4 - read ~/brag/brag.md, write ALL entries under the right
    #      year/month. The user reviews each in the Edit approval.
    write_entries("~/brag/brag.md", entries)               # 15
    # 16 · Step 5 - staff+ coaching debrief, 3-5 specific points, each with
    #      its reasoning.
    coach(entries, clusters)                               # 16
    # 17 · Step 6 - read ~/brag/retro.md, add a newest-first weekly entry:
    #      summary line (+ GitHub counts line), observations, vs. last week's
    #      next steps, next steps.
    update_retro("~/brag/retro.md", clusters)              # 17
    # 18 · Done.
    return done()                                          # 18
```

## Flowchart

```mermaid
flowchart TD
  n1(["1. Trigger: 'brag', 'log this', 'add win', 'brag from calendar', 'weekly brag', or an achievement"]):::start
  n2{"2. Which input format? Formats 1-3 (raw dump, full STAR, freeform) log ONE entry.<br/>Format 4 (calendar review) is the weekly ritual"}

  n2a["2a. Single entry step 1 · Read ~/brag/brag.md to reuse existing tags"]
  n2b["2b. Single entry step 2 · Parse the input, extract the STAR parts present"]
  n2c{"2c. Single entry step 3 · Is any STAR part missing or vague?"}
  n2c1["2c1. Ask ALL missing questions in ONE message and wait: result vague,<br/>task vs action blurred, situation missing, scope unclear"]:::gate
  n2d(["2d. Single entry step 4 · Write the entry directly to ~/brag/brag.md under the right<br/>year/month, newest first. The user reviews it in the Edit approval"]):::state

  n3["3. Step 1 · Resolve the range: the user's dates, else current week Monday-Friday.<br/>A named repo, org, Linear view or Drive folder narrows that source"]
  n4{"4. Step 1 · Path A: does the Google Calendar MCP list_events work?"}
  n4a["4a. Step 1 · Save list_events (end date + 1 day, exclusive) to scratchpad brag-gcal.json,<br/>then run parse_gcal_mcp.py"]
  n4b{"4b. Step 1 · Path B, ICS fallback: does ~/brag/calendar.ical.zip exist?"}
  n4b1(["4b1. STOP - tell the user the zip is absent"])
  n4b2["4b2. Step 1 · Unzip to scratchpad brag-cal/, run parse_ics.py<br/>(end date + 1 day, exclusive)"]
  n5["5. Step 1 · Both scripts keep accepted events only, drop all-day events, resolve overlaps,<br/>carry [OO]/[FT] prefixes. Show the total event count and date range"]

  subgraph dispatch6["6. Step 1.2 · Dispatch four subagents in ONE message, background, parallel, each following references/work-sources.md.<br/>Why: sources take minutes, and the user's validation costs no wall-clock meanwhile.<br/>Each writes scratchpad brag-sources/&lt;source&gt;.md or returns why it was unavailable"]
    direction TB
    n6a["6a. Dispatch Slack subagent (general-purpose, background, parallel)"]:::dispatch
    n6b["6b. Dispatch issue-tracker subagent, Linear or Jira when Linear is absent<br/>(general-purpose, background, parallel)"]:::dispatch
    n6c["6c. Dispatch GitHub subagent (general-purpose, background, parallel)"]:::dispatch
    n6d["6d. Dispatch Google Drive subagent for Docs, Sheets, Slides<br/>(general-purpose, background, parallel)"]:::dispatch
  end

  n7["7. Step 1.5 · Show per-day numbered tables of ALL non-OO events: time, duration, title,<br/>day totals, week grand total"]
  n8{"8. Step 1.5 · USER WAITS: does the user confirm the data looks correct?"}:::gate
  n8a["8a. Step 1.5 · Apply the flagged fix (stale event dropped with its decremented time<br/>restored to overlapping events, missing event, wrong duration), then re-display"]
  n9["9. Step 1.2 · Wait for all four subagents before step 2.<br/>Unavailable or partial sources go at the top of step 2's summary"]
  n10["10. Step 2 · Drop [OO] events. Cluster [FT] events by content, unless one overlaps a non-FT<br/>event (then drop it, a placeholder). Group by title patterns, adapting the base clusters"]
  n11["11. Step 2 · Show a short numbered summary: name (2-3 examples), event count, hours, % of week,<br/>lead count, Total row. Leads attach to matching clusters; the rest form a last<br/>Off-calendar work cluster with no hours. No full event tables yet"]
  n12["12. Step 3 · USER WAITS per cluster: show its full event table, its source leads with links<br/>and the user's role, candidate-entry questions for leads the user authored or decided,<br/>then ask 'Anything worth logging from these?'. Never show the next cluster first"]:::gate
  n13{"13. Step 3 · What did the user reply?"}
  n13a["13a. Step 3 · Ask STAR follow-ups, same gap-filling as the single entry flow.<br/>Open the artifact before citing it, re-read every number at its source,<br/>never assume what happened in meetings"]:::gate
  n13b["13b. Step 3 · Adjust the grouping: combine X and Y, move X to another group, or split"]
  n14{"14. Step 3 · More clusters left?"}
  n15["15. Step 4 · Read ~/brag/brag.md, write ALL entries under the right year/month,<br/>newest first. The user reviews each in the Edit approval"]:::state
  n16["16. Step 5 · Coaching debrief as a staff+ engineer: 3-5 specific points, each with its reasoning"]
  n17["17. Step 6 · Read ~/brag/retro.md, add a newest-first weekly entry: summary line<br/>(plus GitHub counts line), observations, vs. last week's next steps, next steps"]:::state
  n18(["18. Done"])

  n1 --> n2
  n2 -->|"Formats 1-3"| n2a --> n2b --> n2c
  n2c -->|"yes"| n2c1 --> n2d
  n2c -->|"no"| n2d
  n2 -->|"Format 4"| n3 --> n4
  n4 -->|"works"| n4a --> n5
  n4 -->|"fails or unavailable"| n4b
  n4b -->|"absent"| n4b1
  n4b -->|"present"| n4b2 --> n5
  n5 --> n6a
  n5 --> n6b
  n5 --> n6c
  n5 --> n6d
  n5 --> n7 --> n8
  n8 -->|"no, issues flagged"| n8a --> n7
  n8 -->|"yes"| n9
  n6a --> n9
  n6b --> n9
  n6c --> n9
  n6d --> n9
  n9 --> n10 --> n11 --> n12 --> n13
  n13 -->|"skip or next"| n14
  n13 -->|"describes what happened"| n13a --> n14
  n13 -->|"combine, move or split"| n13b --> n12
  n14 -->|"yes, next cluster"| n12
  n14 -->|"no"| n15 --> n16 --> n17 --> n18

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
```
