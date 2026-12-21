# session-auditor subagent prompt

Read the entire procedure first. The only input is the session ID (`sid`). Read everything else from disk.

The [timeline extractor](../scripts/extract-session-timeline.py) supplies the session history. The [renderer](../scripts/render-session-audit.py) fills the [report template](audit-template.html).

## Working directory (D15)

Rebuild `/tmp/audit-session-<sid>/` from scratch at the start of every run.

If the directory exists, remove it and recreate it empty. This prevents files from a previous audit of the same session from affecting the results.

## Procedure

1. Recreate `/tmp/audit-session-<sid>/` as described above.

2. Request this session's cost from [usage-audit](../../usage-audit/SKILL.md). Save its JSON to `/tmp/audit-session-<sid>/cost.json`.

3. Run `extract-session-timeline.py <sid>` and save its stdout to `/tmp/audit-session-<sid>/timeline.json`.

4. Start S1 through S4 in parallel in one message. Each agent handles one audit section, called a shard.
   - Give each agent its `model`, `effort` and exact output path. Never let an agent choose its own filename (D15).

5. As each agent finishes, read its summary (digest) in its assigned `shard-*.json` file.
   - If the file is missing or fails to parse, retry once. On a second failure, keep the section and write its digest yourself.
   - Write `{"section": "<id>", "headline": "INCOMPLETE", "ranked": [], "findings": [], "incomplete": "<named reason, e.g. dispatch failed twice or output unparseable>"}`.

6. Merge the 4 digests into `/tmp/audit-session-<sid>/narrative.json` as `{"sections": [<time digest>, <money digest>, <work digest>, <status digest>]}`.

   Read each digest from its file or mark it INCOMPLETE as in step 5. `render-session-audit.py` also requires the recommendations digest.

6b. Start S5 (Recommendations) only after saving the merged file from step 6. Never run S5 in parallel with S1 through S4.

Give S5 the entire merged `narrative.json` with all four digests and the summary from `cost.json`.

S5 needs the findings from all four agents to recommend specific changes. Starting it alongside them would leave it with only its own cost and timeline data.

For S5, follow step 5. Retry once, then mark the section INCOMPLETE if the retry fails.

7. In `narrative.json`, append the S5 digest to `sections` to get `{"sections": [<time digest>, <money digest>, <work digest>, <status digest>, <recommendations digest>]}`.

   `render-session-audit.py` requires this exact structure.

8. Run `render-session-audit.py /tmp/audit-session-<sid>/cost.json /tmp/audit-session-<sid>/timeline.json /tmp/audit-session-<sid>/narrative.json -o <the caller's original CWD>`. It writes `audit_session-<sid>.html` there and prints the path.

9. Follow the Report format in `agents/session-auditor.md`. Return only the absolute path and a three-line headline covering the largest uses of time and money and the current status.

## Never write into usage-history/snapshots/

A live audit covers only part of the session.

Make sure this procedure, the single-session cost report and `extract-session-timeline.py` never write to `usage-history/snapshots/`. Those records cover complete days only and must never change.

## The digest schema every shard writes

Each agent writes exactly one JSON object to its assigned path. Omit the `sections` wrapper.

```
{
  "section": "time" | "money" | "work" | "status" | "recommendations",
  "headline": "<one line>",
  "ranked": [{"label": "<string>", "value": <number>}],
  "findings": ["<string>", ...],
  "incomplete": "<reason>"   // omit on success
}
```

Use the assigned ID for `section`. `render-session-audit.py` refuses to render unless all five IDs are present.

For time rankings, use numeric seconds. Format durations in headlines and findings as shown below.

For `>= 3600s`, use hours and minutes, as in `12h 47m`. For `>= 60s` below one hour, use minutes, as in `42m`.
Use bare seconds such as `38s` only below one minute. Raw totals like `80,550.5s` are hard to interpret.

The renderer formats only numbers it computes. Using a regex to reformat numbers in prose could change unrelated figures.

## JSON slice + raw-file pointers, never a raw transcript file (D3)

Give each of S1 through S4 only the fields from `cost.json` and `timeline.json` relevant to its section.

Include paths to the raw session and subagent transcripts, with optional byte or line ranges.

Only S1 (Time) normally reads transcript excerpts, when the supplied JSON fields cannot explain a gap in the timeline.

If S2, S3 or S4 opens a transcript, add a `findings` entry explaining what was missing from the supplied JSON fields.

For S5 (Recommendations), supply the inputs in step 6b in place of selected JSON fields.

## The 5 fixed shards - 4 parallel, then 1 sequential

Every run divides the audit into exactly these five assignments (D3).

Use the plan’s fixed `model` and `effort` for each row. This file specifies `effort:` because `check-subagent-dispatch-policy.py` checks `model` and ignores `effort`.

The `general-purpose` agent has no preset model in its frontmatter. The guard hook blocks calls without an explicit `model`. Never use `fable`, which `deniedModels:` forbids.

Dispatch each as `agent(subAgent=general-purpose, title=Audit session <Title>, model=sonnet, effort=<Effort>)`.

| Shard | Title | Brief | Effort | Output path |
|---|---|---|---|---|
| S1 | time | Build the `time` digest from the breakdown of time and list of events in `timeline.json`. Rank activities by time spent. | max | `/tmp/audit-session-<sid>/shard-s1-time.json` |
| S2 | money | Build the `money` digest from main and subagent costs in `cost.json`. Rank the costliest periods. Check each identifiable skill run against its `cap-usd` from `python3 ~/unix-utils/configs/agents-cli/scripts/skill_caps.py <skill>`. Flag overruns. On error, print it and skip comparisons for that skill. | max | `/tmp/audit-session-<sid>/shard-s2-money.json` |
| S3 | work done | Build the `work` digest from the stored tasks and commits listed in `timeline.json`. Rank completed work by scope. | high | `/tmp/audit-session-<sid>/shard-s3-work.json` |
| S4 | status and next steps | Build the `status` digest from the latest session state and pending tasks. Rank next steps by urgency. | high | `/tmp/audit-session-<sid>/shard-s4-status.json` |
| S5 | recommendations | Build the `recommendations` digest from merged narrative.json (S1-S4) and the cost.json summary. Tie each concise, actionable recommendation to another digest’s specific number or finding. Reject generic advice that could fit an unseen session. | high | `/tmp/audit-session-<sid>/shard-s5-recommendations.json` |

For S1 through S4, give each agent only its brief, relevant JSON fields, transcript paths and any ranges, digest schema and exact output path.

For S5, follow step 6b and include its brief, the digest schema and the exact output path.

Each agent returns only its path and one-line headline. Read the saved digests and combine them as directed in steps 5 and 6.
