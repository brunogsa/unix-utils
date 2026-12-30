---
name: brag
description: "On explicit request, log an achievement as a STAR entry or review a week of calendar events against Slack, Linear, Jira, GitHub and Drive."
user-invocable: true
disable-model-invocation: true
---

# BRAG - Log Work Accomplishments

Start only when the user invokes `/brag` in Claude Code or [`$brag` in Codex](agents/openai.yaml). Record accomplishments in `~/brag/brag.md` using STAR (Situation, Task, Action, Result).

## Input Formats

**Format 1 - Raw dump (phone capture):**
```
BRAG [date]: [what you did] / [why it mattered] / [any numbers]
```

**Format 2 - Full STAR:**
```
BRAG [date]: [title]
S: [context/problem]
T: [your job]
A: [what you did]
R: [outcome]
```

**Format 3 - Freeform natural language:**

The user describes what happened in their own words.

**Format 4 - Calendar review, crossed with work sources:**
```
brag from calendar 2026-03-15 to 2026-03-21
brag from calendar
brag from calendar, github acme-org/acme-repo, linear <view URL>, drive <folder URL>
```
If the user omits the date range, use Monday through Friday of the current week.

A repo, organization, Linear view or Drive folder in the request limits that source. Otherwise, cover everything the user touched in each source.

## brag.md Format Rules

- Start the title with an action verb. Prefer "Migrated X to Y" over "X migration project".
- Use lowercase tags with hyphens between words. Reuse tags from `~/brag/brag.md` first. Common tags include #architecture, #leadership, #delivery, #incident, #mentoring, #process, #cost-savings, #cross-team and #debugging.

- Date the entry when the work happened. Use the available evidence and ask for the date if only the user can establish it.
- Aim for one line per STAR letter, with a maximum of three. Never use nested bullets or paragraphs.
- Write in plain English. Describe specific results without exaggeration or unsupported claims.
- Separate entries in the same month with `---`.
- Sort entries within each month by date, newest first.

### Entry format

```markdown
#### [Title - action-oriented, what you did]

- **Date:** YYYY-MM-DD
- **Tags:** #tag1 #tag2
- **S:** [Context/problem in one line]
- **T:** [Your specific responsibility]
- **A:** [What you did - 1 to 3 lines max]
- **R:** [Measurable outcome or observable change]
```

### Document structure

```markdown
## YYYY

### YYYY-MM MonthName

[entries, newest first]
```

Create year and month sections as needed.

- Insert entries under the correct year/month. Create the section if it doesn't exist.
- Sort each month by date, **newest entries first**.

## Workflow - Single Entry (Formats 1-3)

1. Read `~/brag/brag.md` to check existing tags.
2. Identify which parts of STAR the user already described.
3. If any part is missing or vague, ask ALL outstanding questions in one message. Common gaps include the following.
   - Result vague → "What changed? Any numbers, timelines, before/after?"
   - Task vs Action blurred → "What were you *supposed* to do vs what you *actually* did?"
   - Situation missing → "What was the problem or trigger?"
   - Scope unclear → "Solo, leading, or contributing?"

4. Format the entry and write it directly to `~/brag/brag.md` under the correct year/month section. The user reviews it in the Edit tool approval.

## Workflow - Calendar Review (Format 4)

Use the calendar export for the weekly BRAG review, typically on Friday.

[`assets/flowchart.md`](assets/flowchart.md) shows the workflow for human readers. Do not load it.

### Step 1 - Parse & deduplicate

Use the [Google Calendar parser](scripts/parse_gcal_mcp.py) for connector results and the [iCalendar parser](scripts/parse_ics.py) for exports. For maintenance, see the [helper modules](scripts/), [type checker settings](scripts/pyrightconfig.json) and [tests](scripts/tests/).

Try the Google Calendar connector (MCP) first. If it fails or is unavailable, use the iCalendar export (ICS).

**Path A - Google Calendar MCP (preferred):**
- Call `mcp__claude_ai_Google_Calendar__list_events` with `startTime` = start date, `endTime` = end date + 1 day (exclusive), `orderBy: startTime`, `pageSize: 250`
- Save the result to `<scratchpad>/brag-gcal.json`
- Run the parser with an exclusive end date. Add one day to the user's inclusive end date.
  ```bash
  python3 ~/.claude/skills/brag/scripts/parse_gcal_mcp.py <scratchpad>/brag-gcal.json <start_date> <end_date+1>
  ```

**Path B - ICS fallback (if MCP fails or is unavailable):**
- Unzip `~/brag/calendar.ical.zip` to `<scratchpad>/brag-cal/` and find the `.ics` inside
- Run the parser with an exclusive end date. Add one day to the user's inclusive end date.
  ```bash
  python3 ~/.claude/skills/brag/scripts/parse_ics.py <ics_path> <start_date> <end_date+1>
  ```
  If the zip is absent, inform the user and stop.

Both scripts return a JSON array of `{start, day, summary, duration_min}` sorted by start time. Both apply the same filters.
- **Accepted-only.** Skip declined, tentative and unanswered events.
- **All-day filter.** Skip date-only events because they mark calendar dates.
- **Overlapping events.** For non-OO overlaps, favor the event created last. Break ties by later start time. Subtract the overlap from the other event and drop it if no time remains.

- **`[OO]` / `[FT]` prefixes.** Keep the user's markers for out-of-office and focus time in event titles.

Display the total event count and date range.

**Stale calendar entries.** The calendar may show an event as accepted even if the user declined verbally or missed it.

When the user flags a stale event, drop it. Restore any time deducted from overlapping events.

### Step 1.2 - Gather work-source signals

Immediately after Step 1, dispatch four background subagents in one message before showing the Step 1.5 table.

Assign one each to **Slack**, the **issue tracker** (Linear, or Jira if Linear is absent), **GitHub** and **Google Drive** (Docs, Sheets, Slides).

- Reading all pages can take minutes. The user can check each day's events while the agents work.

Pass each agent the inclusive date range (`YYYY-MM-DD`), any source limits from the request and the main scratchpad path. Tell it to follow [the source-specific instructions](references/work-sources.md).

Each subagent checks its tools and writes possible accomplishments (leads), dates and links to `<scratchpad>/brag-sources/<source>.md`. If it cannot access its source, it reports why.

Wait for all four before Step 2, and list any unavailable or partial source at the top of the Step 2 summary.

### Step 1.5 - Per-day validation

Before grouping events by topic, show the user ALL non-OO events by day in chronological order.

- For each day, show a numbered table with time, duration, and event title.
- Include a day total (excluding OO) and a week grand total at the bottom.

This step lets the user catch missing events, incorrect durations, or stale entries before proceeding.

Wait for the user to confirm the data looks correct. If they flag issues (e.g., "I declined X", "Y is missing"), correct the tables and show them again.

### Step 2 - Cluster by theme

Exclude `[OO]` events from clustering (personal/out-of-office).

- Group `[FT]` events with regular events by content. For example, put `[FT] Learn, PoCs` in the PoCs/learning cluster.
- Drop `[FT]` events that overlap with non-FT events (the FT block was a placeholder).

Group events with similar titles into clusters. Start with these groups and rename, merge or add groups to fit the events.
- Coordination and organization (Slack, aligning plans, organizing your work, notes)
- Team routines (daily meetings, retrospectives, backlog refinement, handovers)
- Cross-team meetings (weeklies, status, strategy)
- 1:1s / mentorship (coffee chats, career conversations)
- PoCs / learning
- Reviews (RFC, ADR, design)

First show a numbered list of cluster names with event counts, hours and percentage of the week's total time.

- Include a **Total** row at the bottom.
- Do NOT show the full event tables yet.

Use `Cluster name (2-3 examples from that cluster)` for each name, e.g., "Reviews (RFC Auth Hub, Design Pedidos Omicron, ADR OMS NF)".

This helps the user quickly judge if events landed in the right cluster.

When showing a cluster's event table, include the cluster's total time and its percentage of the total week in the header.

Match leads from Step 1.2 to clusters by topic. For example, pair a PR with its coding block or a Slack thread with its meeting.

- Put leads that match no calendar block in an extra **Off-calendar work** cluster, listed last with no hours.
  - PRs, reviews and Slack incident threads often happen outside scheduled events.

- Add each cluster's lead count to its summary line, e.g. "Coding (...) - 6h, 15% - 4 PRs, 2 issues".

### Step 3 - Iterate cluster by cluster

Walk through one cluster at a time.
1. Show the full event table for the current cluster (with #, day/time, title, duration)
2. Under it, list the cluster's source leads, each with its link and the user's role in it.
3. Ask about possible entries when the user authored the work, received the assignment or participated in a decision, incident or design thread.
4. Ask "Anything worth logging from these?"
5. Wait for user input before moving to the next cluster

Describe what the original source shows. Ask only for details it cannot establish.

"PR #2183 by Rodrigo, titled 'corrige substituição de kit por SKU filho', approved by you on 07-02. Log it? What was your part beyond the review?"

Check each lead against the source because summaries can misstate the details.

- Open the PR, issue or thread before citing it. Never quote a lead's wording.
- Re-read every number at its source, or drop it.
- Describe an unmerged PR as "opened", never "shipped". Name the author if someone else wrote it.
- Quote praise only when the original artifact names the user individually. Omit team-wide praise.
- A calendar title with no lead and no user answer counts toward hours only, never an entry.

Follow the user's response.
- "skip" - move to next cluster
- If the user describes what happened, ask about missing STAR details as you would for a single entry.
- "combine X and Y into one entry" - merge related items
- "move X to a different group" or "split this" - adjust grouping
- "next" or "proceed" - done with this cluster, move on

Ask what happened in meetings without assuming the answer.
Do NOT show the next cluster until the user says to proceed.

### Step 4 - Write

After all clusters are processed, read `~/brag/brag.md` and write all entries directly under the correct year/month sections.

The user reviews each entry in the Edit tool approval. Skip separate confirmation.

### Step 5 - Coaching debrief

After writing the entries, coach the user as a senior staff+ engineer would. Consider how AI affects the work.
- Explain what to change next week and why. Name the cluster, pattern or decision behind each suggestion.

- Explain how each suggestion affects career growth, the reach of the user's work or effectiveness.
- Limit feedback to 3-5 points. Prioritize changes with the greatest effect.

### Step 6 - Update retro.md

After the coaching debrief, read `~/brag/retro.md` and add a new weekly entry under the correct year section.

Sort weekly entries by date, **newest first**, as in `brag.md`. Include the following in each entry.
- **Summary line:** total hours, top 3 clusters by time, coding hours, and the GitHub counts line from `brag-sources/github.md` when Step 1.2 gathered it
- **Observations:** patterns, changes since previous weeks and moments that had the greatest effect
- **vs. last week's next steps:** check each item from the previous entry (done / partial / not done)
- **Next steps:** 3-5 actionable items for the following week

Compare actual results with the targets table at the top of `retro.md`. Track patterns across weeks.

## Anti-patterns

- Don’t exaggerate. Describe a config fix as such. Avoid claims like "ensured system reliability."
- Write one entry per input only when the user describes or confirms it. Use source leads to ask questions.
- Don't write to Slack, Linear, Jira, GitHub or Google Drive. Every source is read-only.
- Don't reformat existing entries unless asked.
- Don't suggest "you could also add..."
- Don't guess results. Ask.

