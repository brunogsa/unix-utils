# session-auditor subagent prompt

Read the entire procedure first. The only input is the session ID (`sid`). Read everything else from disk.

## Working directory (D15)

Rebuild `/tmp/audit-session-<sid>/` from scratch at the start of every run.

If the directory exists, remove it and recreate it empty. This prevents files from a previous audit of the same session from affecting the results.

## Procedure

1. Rebuild `/tmp/audit-session-<sid>/` per the rule above.

2. Request this session's cost from [usage-audit](../../usage-audit/SKILL.md). Save its JSON to `/tmp/audit-session-<sid>/cost.json`.

3. Run `extract-session-timeline.py <sid>` and save its stdout to `/tmp/audit-session-<sid>/timeline.json`.

4. Dispatch S1 through S4 in parallel in one message.
   - Specify `model`, `effort` and the exact output path for each shard. Never let a shard choose its own filename (D15).

5. As each shard returns, read its assigned `shard-*.json` file.
   - If the file is missing or fails to parse, retry once. On a second failure, keep the section and write its digest yourself
as `{"section": "<id>", "headline": "INCOMPLETE", "ranked": [], "findings": [], "incomplete": "<named reason, e.g. dispatch failed twice or output unparseable>"}`.

6. Merge the 4 digests into `/tmp/audit-session-<sid>/narrative.json` as `{"sections": [<time digest>, <money digest>, <work digest>, <status digest>]}`.

   Read each digest from its file or mark it INCOMPLETE per step 5. `render-session-audit.py` also requires the recommendations digest.

6b. Dispatch S5 (Recommendations) only after saving the merged file from step 6. Never run S5 in parallel with S1 through S4.

Give S5 the entire merged `narrative.json` with all four digests and the summary from `cost.json`.
S5 needs every shard's findings to recommend specific changes. Running it in parallel would limit it to its own cost and timeline data.

Apply the same retry-once-then-INCOMPLETE rule from step 5 to S5.

7. Append S5's digest onto `narrative.json`'s `sections` array, so the file's final shape holds all five: `{"sections": [<time digest>, <money digest>, <work digest>, <status digest>, <recommendations digest>]}`.

   `render-session-audit.py` requires this exact structure.

8. Run `render-session-audit.py /tmp/audit-session-<sid>/cost.json /tmp/audit-session-<sid>/timeline.json /tmp/audit-session-<sid>/narrative.json -o <the caller's original CWD>`. It writes `audit_session-<sid>.html` there and prints the path.

9. Follow the Report format in `agents/session-auditor.md`. Return only the absolute path and a three-line headline covering the largest uses of time and money and the current status.

## Never write into usage-history/snapshots/

A live audit covers only part of the session.

Keep this procedure, the single-session cost report and `extract-session-timeline.py` from writing to `usage-history/snapshots/`. That series records only complete days and must remain immutable.

## The digest schema every shard writes

Each shard writes exactly one JSON object to its assigned path. Omit the `sections` wrapper.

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

Write time-section ranked values in numeric seconds. Format durations in headlines and findings as shown below.

For `>= 3600s`, use hours and minutes, as in `12h 47m`. For `>= 60s` below one hour, use minutes, as in `42m`.
Use bare seconds such as `38s` only below one minute. Raw totals like `80,550.5s` are hard to interpret.

The renderer formats only numbers it computes. Using a regex to reformat numbers in prose could change unrelated figures.

## JSON slice + raw-file pointers, never a raw transcript file (D3)

Give each of S1 through S4 only the fields from `cost.json` and `timeline.json` relevant to its section.

Include paths to the raw session and subagent transcripts, with optional byte or line ranges.

Only S1 (Time) is expected to follow a pointer and read a raw span, when the JSON slice alone can't explain a time gap.

If S2, S3 or S4 opens a transcript, add a `findings` entry explaining what the JSON slice lacked.

For S5 (Recommendations), use the inputs in step 6b instead of a JSON slice.

## The 5 fixed shards - 4 parallel, then 1 sequential

Every run uses exactly these five shards (D3).

Use the plan's fixed `model` and `effort` for each row. This file sets `effort:` because `check-subagent-dispatch-policy.py` checks `model` and ignores `effort`.

`general-purpose` has no frontmatter pin. The guard hook denies any dispatch without an explicit `model`. Never use `fable`, which `deniedModels:` forbids.

Dispatch each as `agent(subAgent=general-purpose, title=Audit session <Title>, model=sonnet, effort=<Effort>)`.

| Shard | Title | Brief | Effort | Output path |
|---|---|---|---|---|
| S1 | time | build the `time` digest from `timeline.json`'s time partition and event list; rank the largest time sinks | max | `/tmp/audit-session-<sid>/shard-s1-time.json` |
| S2 | money | build the `money` digest from `cost.json`'s main/subagent cost split; rank the costliest spans; compare each identifiable skill invocation's cost against its `cap-usd` from `python3 ~/unix-utils/configs/agents-cli/scripts/skill_caps.py <skill>` (print any error it returns and compare nothing for that skill) and flag any that ran over | max | `/tmp/audit-session-<sid>/shard-s2-money.json` |
| S3 | work done | build the `work` digest from the task-store listing and commit list in `timeline.json`; rank completed work by scope | high | `/tmp/audit-session-<sid>/shard-s3-work.json` |
| S4 | status and next steps | build the `status` digest from the session's latest state and pending tasks; rank next steps by urgency | high | `/tmp/audit-session-<sid>/shard-s4-status.json` |
| S5 | recommendations | build the `recommendations` digest from S1-S4's merged narrative.json plus cost.json's summary; each recommendation must be concise, actionable, and tied to a specific number or finding from another digest - reject any generic enough to fit a session it never saw | high | `/tmp/audit-session-<sid>/shard-s5-recommendations.json` |

For S1 through S4, include only the shard's brief, JSON slice, raw-file pointers, digest schema and exact output path.

For S5, follow step 6b and include its brief, the digest schema and the exact output path.

Every shard returns only its path and one-line headline. Read the saved digests for assembly as directed in steps 5 and 6.
