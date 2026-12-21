---
words-budget: off
lines-budget: off
---

# Brag entry and calendar review flow

Log one accomplishment or turn a week of calendar events and source leads into entries and a retrospective. The [owning skill](../SKILL.md) defines the workflow.

## Glossary

- **Cluster and placeholder**. A cluster groups related events and leads by theme. If focus time overlaps an ordinary event, treat it as a placeholder and exclude it from totals.

- **Edit approval**. The permission prompt authorizes writing the confirmed entry to `brag.md`.

- **`[FT]`** marks focus time. Drop it as a placeholder when it overlaps an ordinary event.

- **Model Context Protocol (MCP)** supplies Google Calendar events. An iCalendar (ICS) archive is the fallback.

- **`[OO]`** marks personal or out-of-office time. It is excluded from the totals and clusters.

- **Single-entry formats** are a raw dump, a full STAR outline, or a freeform account. A calendar review works through a week at a time.

- A **source lead** points to work found outside the calendar. List leads that match no event under **Off-calendar work** without assigning hours.

- **STAR** means Situation, Task, Action, Result. Each entry follows this format.

## Flowchart

### From a single entry or calendar request to recorded achievements

~~~mermaid
flowchart TD
  selectRun["Select single-entry or calendar review"]:::start
  calendar["Load calendar events and validate them while sources run"]
  clusters["Review themed clusters and record entries"]
  saved(["Single entry written"])
  stopped(["Report missing iCalendar archive"])

  selectRun -->|"Single achievement"| saved
  selectRun -->|"Calendar dates and source filters resolved"| calendar
  calendar -->|"Calendar confirmed and source results collected"| clusters
  calendar -->|"No connector events or local archive"| stopped

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
~~~

### Select single-entry or calendar review

~~~mermaid
flowchart TD
  n1(["1. Invoke brag, log an achievement, or request a calendar review"]):::start
  n1 --> n2{"2. Calendar review requested?"}
  n2 -->|"No"| n2a["2a. Step 1 · Read brag.md to reuse tags"]
  n2a --> n2b["2b. Step 2 · Extract the supplied STAR fields"]
  n2b --> n2c{"2c. Step 3 · STAR details missing or vague?"}
  n2c -->|"Yes"| n2c1["2c1. Ask all missing questions together and wait"]:::gate
  n2c -->|"No"| n2d
  n2c1 --> n2d(["2d. Step 4 · Write the entry under the correct month via Edit approval"]):::state
  n2 -->|"Yes"| n3(["3. Step 1 · Resolve dates and source filters for calendar review"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Load calendar events and validate them while sources run

Each worker writes dated leads and links to the session scratchpad or returns why its source was unavailable.

~~~mermaid
flowchart TD
  n4{"4. Step 1 · Google Calendar connector request succeeded?"}
  n4 -->|"Yes"| n4a["4a. Save connector response to scratchpad and parse accepted events"]:::state
  n4 -->|"No"| n4b{"4b. Local iCalendar archive exists?"}
  n4b -->|"No"| n4b1(["4b1. Report the missing archive and stop"])
  n4b -->|"Yes"| n4b2["4b2. Extract the archive to scratchpad and parse accepted events"]:::state
  n4a --> n5
  n4b2 --> n5
  n5["5. Step 1 · Report event count and range after filtering and resolving overlaps"]
  n5 --> n6["6. Step 1.2 · Start four source dispatches in one message"]
  n6 --> n6a["6a. Dispatch general-purpose for Slack · background · ∥"]:::dispatch --> n9
  n6 --> n6b["6b. Dispatch general-purpose for Linear or Jira · background · ∥"]:::dispatch --> n9
  n6 --> n6c["6c. Dispatch general-purpose for GitHub · background · ∥"]:::dispatch --> n9
  n6 --> n6d["6d. Dispatch general-purpose for Google Drive · background · ∥"]:::dispatch --> n9
  n6 --> n7["7. Step 1.5 · Show numbered daily event tables and time totals"]
  n7 --> n8{"8. Step 1.5 · User confirms the calendar data?"}:::gate
  n8 -->|"Corrections"| n8a["8a. Correct entries and restore overlap time for removed events"] --> n7
  n8 -->|"Confirmed"| n9(["9. Step 1.2 · Collect all four source results before clustering"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

### Review themed clusters and record entries

~~~mermaid
flowchart TD
  n10["10. Step 2 · Cluster by theme after excluding out-of-office and overlapping placeholders"]
  n10 --> n11["11. Step 2 · Summarize clusters and leads, flagging unavailable or partial sources"]
  n11 --> n12["12. Step 3 · Show one cluster with event table, linked leads, and questions"]:::gate
  n12 --> n13{"13. Step 3 · How did the user respond?"}
  n13 -->|"Describes work"| n13a["13a. Step 3 · Verify sources, ask STAR follow-ups, and wait to proceed"]:::gate --> n14
  n13 -->|"Regroup"| n13b["13b. Step 3 · Combine, move, or split entries and redisplay"] --> n12
  n13 -->|"Skip or proceed"| n14{"14. Step 3 · Another cluster to review?"}
  n14 -->|"Yes"| n12
  n14 -->|"No"| n15["15. Step 4 · Write all confirmed entries under their months via Edit approval"]:::state
  n15 --> n16["16. Step 5 · Give three to five specific coaching points with reasons"]
  n16 --> n17["17. Step 6 · Record weekly summary, observations, previous actions, and next steps"]:::state
  n17 --> n18(["18. Finish weekly review"])

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef dispatch fill:#dbeafe,stroke:#2563eb,stroke-width:2px
  classDef state fill:#dcfce7,stroke:#16a34a,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
  classDef hook fill:#e5e7eb,stroke:#4b5563,stroke-width:2px
~~~

## Pseudo-code

Function names represent orchestrator actions. Numbered comments match nodes in the flowchart.

~~~python
# 1 · Entry: the user says "brag ..." / "log this" / "add win" / "brag from calendar ...".
def brag(user_input):
    # 2 · Which input format? Formats 1-3 (raw dump, full STAR, freeform) log
    #     ONE entry; Format 4 (calendar review) is the weekly ritual.
    if not user_input.is_calendar_review:                  # 2 ·
        return single_entry(user_input)
    return calendar_review(user_input)


def single_entry(user_input):
    # 2a · Step 1 - read ~/brag/brag.md to reuse existing tags.
    tags = read("~/brag/brag.md").tags                     # 2a ·
    # 2b · Step 2 - extract whatever STAR components are present.
    star = parse_star(user_input)                          # 2b ·
    if star.has_missing_or_vague_parts:                    # 2c · Step 3
        # 2c1 · Step 3 - ALL missing questions in ONE message (result
        #       vague, task vs action blurred, situation missing, scope
        #       unclear). The user waits here; never guess a result.
        star = ask_user(star.missing_questions)            # 2c1 ·
    # 2d · Step 4 - write straight to ~/brag/brag.md under the right
    #      year/month, newest first. The user reviews it in the Edit approval.
    write_entry("~/brag/brag.md", star, tags)              # 2d ·


def calendar_review(user_input):
    # 3 · Step 1 - no range given means the current week, Monday to Friday.
    #     A repo, org, Linear view or Drive folder in the invocation narrows
    #     that source.
    start, end = user_input.range or current_week()        # 3 ·
    # 4 · Step 1 - Path A first: the Google Calendar MCP.
    try:
        events = try_gcal_mcp(start, end)                  # 4 ·
        # 4a · list_events (end date + 1 day, exclusive) saved to
        #      <scratchpad>/brag-gcal.json, then parse_gcal_mcp.py.
        events = run_parse_gcal_mcp(events, start, end)    # 4a ·
    except McpFailedOrUnavailable:
        # 4b · Path B - ICS fallback from ~/brag/calendar.ical.zip.
        if not exists("~/brag/calendar.ical.zip"):         # 4b ·
            # 4b1 · Tell the user the zip is absent and stop.
            return stop("calendar.ical.zip is absent")     # 4b1 ·
        # 4b2 · Unzip to <scratchpad>/brag-cal/, run parse_ics.py
        #       (end date + 1 day, exclusive).
        events = run_parse_ics(unzip_calendar(), start, end)   # 4b2 ·
    # 5 · Step 1 - both scripts keep accepted events only, drop all-day
    #     events, resolve overlaps, carry [OO]/[FT] prefixes. Show the total
    #     event count and the date range.
    show_count_and_range(events)                           # 5 ·

    # 6 · Step 1.2 - right after step 1, ONE message dispatches four
    #     background subagents, each following references/work-sources.md
    #     and writing <scratchpad>/brag-sources/<source>.md (or returning why
    #     its source was unavailable). They run while the user validates.
    slack = dispatch_background("slack")                   # 6a ·
    tracker = dispatch_background("linear-or-jira")        # 6b ·
    github = dispatch_background("github")                 # 6c ·
    drive = dispatch_background("google-drive")            # 6d · Docs, Sheets, Slides

    # 7 · Step 1.5 - per-day numbered tables of ALL non-OO events, day totals,
    #     week grand total.
    show_per_day_tables(events)                            # 7 ·
    while True:
        # 8 · The user waits-and-confirms here, before any clustering.
        reply = ask_user("data looks correct?")            # 8 · Step 1.5
        if reply.confirms:
            break
        # 8a · Drop stale events (restore decremented time to overlapping
        #      events), add missing ones, fix durations, then re-display.
        events = apply_user_corrections(events, reply)     # 8a ·
        show_per_day_tables(events)                        # 8a ·

    # 9 · Step 1.2 - wait for all four subagents before step 2. Any
    #     unavailable or partial source goes at the top of step 2's summary.
    leads = wait_for_all(slack, tracker, github, drive)           # 9 ·

    # 10 · Step 2 - drop [OO] events; cluster [FT] events by content, unless
    #      one overlaps a non-FT event (then drop it, it was a placeholder).
    #      Base clusters adapt to the data.
    clusters = cluster_by_theme(events)                    # 10 ·
    # 11 · Step 2 - short numbered summary: name (2-3 examples), event count,
    #      hours, % of week, lead count, Total row. Leads attach to the
    #      cluster they match; the rest form a last "Off-calendar work"
    #      cluster with no hours. No full event tables yet.
    show_cluster_summary(clusters, leads)                  # 11 ·

    entries = []
    i = 0
    while True:
        # 12 · Step 3 - one cluster at a time: full event table, then its
        #      source leads with links and the user's role, candidate-entry
        #      questions for leads the user authored or decided, then ask
        #      "Anything worth logging from these?". NEVER show the next
        #      cluster until the user says to proceed.
        reply = ask_user(show_cluster(clusters[i]))        # 12 ·
        match reply.kind:                                  # 13 · Step 3
            case "describe":
                # 13a · STAR follow-ups, same gap-filling as the single
                #       entry flow. Open the artifact before citing it and
                #       re-read every number at its source.
                entries.append(ask_star_followups_and_wait_to_proceed(reply))  # 13a · Step 3
            case "combine" | "move" | "split":
                # 13b · Adjust the grouping, then re-show this cluster.
                clusters = adjust_grouping(clusters, reply)    # 13b · Step 3
                continue                                   # back to 12
            case "skip" | "next":
                pass
        i += 1
        if i == len(clusters):                             # 14 · Step 3
            break

    # 15 · Step 4 - read ~/brag/brag.md, write ALL entries under the right
    #      year/month. The user reviews each in the Edit approval.
    write_entries("~/brag/brag.md", entries)               # 15 ·
    # 16 · Step 5 - staff+ coaching debrief, 3-5 specific points, each with
    #      its reasoning.
    coach(entries, clusters)                               # 16 ·
    # 17 · Step 6 - read ~/brag/retro.md, add a newest-first weekly entry:
    #      summary line (+ GitHub counts line), observations, vs. last week's
    #      next steps, next steps.
    update_retro("~/brag/retro.md", clusters)              # 17 ·
    # 18 · Done.
    return done()                                          # 18 ·
~~~
