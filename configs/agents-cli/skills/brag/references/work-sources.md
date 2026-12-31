# Work sources - per-source gathering for the calendar review

Each subagent dispatched in Step 1.2 of `SKILL.md` reads this file for its assigned source. The main session skips it.

Every source is **read-only**. Never post, react, comment, change status, share or edit anything in Slack, Linear, Jira, GitHub or Google Drive.

## Shared rules for every source

- First check access with ToolSearch for MCP tools, `gh auth status` for GitHub and the [issue-tracker skill](../../issue-tracker/SKILL.md)'s Check access operation with tracker `jira`. If none work, return "unavailable: <reason>" and stop.
  - Slack and Linear tools load on demand, so the main session cannot verify availability for you.

- Use inclusive `YYYY-MM-DD` dates. For "after" and "before" filters, use the start date and the day after the end date.

- Stop at 50 turns. If you run short, write what you have and say in the Coverage line which days or items were not covered.
  - A subagent that reaches the 64-turn limit loses everything it gathered.

- Save each tool result unchanged to `<scratchpad>/brag-sources/raw/<source>-<n>.json`, then use a Python script to compute counts and build lists.
  - A past run copied Linear IDs incorrectly. Raw files let the main session check each row.

- Follow all pages until the source reports no next page.
  - A past run sampled 20 Slack results per week and missed most of the user's messages.

- Group items by the day they merged, finished or appeared. Ignore the last update time.
  - A bulk status change can make a team appear to finish many items on one day.

- Record the user's role in each item (author, reviewer, assignee, creator, commenter or person mentioned).
  - The main session must avoid crediting the user for someone else's work.

- Link each artifact and describe only what it shows. Omit "led", "drove", "owned" and claims about impact.
  - An earlier digest exaggerated "candidate brag items", so the main session had to verify each one again.

## Output file

Write `<scratchpad>/brag-sources/<source>.md` in this format, newest day last.

```markdown
# <Source> - <start> to <end>

Coverage: <what was queried, page count, anything skipped or rate-limited>

## YYYY-MM-DD (Ddd)
- <kind> | <role> | <title or one-line gist> | <link>
```

Return only the coverage line, daily counts and failures to the main session. Leave the item list in the file.

## Slack

Use ToolSearch `select:mcp__claude_ai_Slack__slack_search_public_and_private,mcp__claude_ai_Slack__slack_read_thread`. The search tool's description gives the signed-in user's ID. Use it as `<ME>`.

- Search the user's messages one day at a time with `filters: "from:<@ME> on:YYYY-MM-DD"`, `sort: timestamp` and `sort_dir: asc`. Follow `cursor` to the end.

- Search daily for messages addressed to the user with `filters: "<@ME> on:YYYY-MM-DD"`. These can include requests, thanks and praise.

- Read the thread (`slack_read_thread`) before listing any item that looks like a decision, incident, design review, or praise, and quote the decisive line.

- Copy each result's permalink as its link. When a result has none, write the channel id and ts instead of guessing a workspace URL.

- Read at most 15 threads per week, picking the ones with the most replies from the user.

- Skip personal chatter, lunch, and logistics unless it explains an absence (sick, access loss, travel).

## Issue tracker

If you are checking the issue tracker, read [the tracker instructions](work-tracker.md).

## GitHub

Use `gh`. Run `gh api user --jq .login` once and paste the login literally into later commands. Never put it inside `$(...)`.

- Find PRs the user authored that merged during the period with `gh search prs --author=@me --merged-at=<start>..<end> --json number,title,repository,url,createdAt,closedAt --limit 200`.

- To find PRs the user opened during the period, repeat the search with `--created=<start>..<end>` as the date filter and include `state` in `--json`. An unmerged PR is "opened", never "shipped".

- Find PRs the user may have reviewed during the period with `gh search prs --reviewed-by=@me --updated=<start>..<end> --json number,title,repository,url,author --limit 200`.

- Fetch the user's reviews for each matching PR with `gh api --paginate repos/<owner>/<repo>/pulls/<n>/reviews --jq '[.[]|select(.user.login=="<login>")|{submitted_at,state}]'`.
  - Keep only reviews with `submitted_at` in range. `--updated` includes updates by anyone.

- After filtering, start the output file with one line per week in the format `PRs authored N, merged N, reviewed N (N review submissions)`. The retrospective uses this line verbatim.

- Limit the search with `--repo <owner/repo>` or `--owner <org>` when the request names a repository or organization.

- The search API allows 30 requests per minute. On a rate-limit error, wait for the reset and resume from saved raw files. Never repeat completed calls.

## Google Drive

Use ToolSearch `select:mcp__claude_ai_Google_Drive__search_files,mcp__claude_ai_Google_Drive__list_file_revisions,mcp__claude_ai_Google_Drive__get_file_metadata`.

Times in queries are RFC 3339 with the user's UTC offset, e.g. `2026-11-09T00:00:00-03:00`.

- Find files created during the period using `search_files` with `creator = 'me' and createdTime >= '<start>' and createdTime < '<end+1>'`. Include only the three file types below.

- Find files the user may have edited during the period using `search_files` with `'me' in writers and modifiedTime >= '<start>'` and the same file types.
  - Omit the upper bound because `modifiedTime` records the latest edit by anyone. A colleague's later edit could hide the user's work.

- Restrict both searches to `(mimeType = 'application/vnd.google-apps.document' or mimeType = 'application/vnd.google-apps.spreadsheet' or mimeType = 'application/vnd.google-apps.presentation')`.

- Pass `excludeContentSnippets: true` and `includeRichMetadata: true`, and follow `nextPageToken` to the end.

- For up to 40 files the user may have edited, call `list_file_revisions` for each. Keep a file only if the user made a revision during the period.
  - If revisions do not name who made them, list the file as "edited, author unknown".

- Add a `folder` clause (`'<folderId>' in ancestors`) when the request names a Drive folder.

- List each document's type, title, creation or edit dates for the user, and link. Leave the content unread. The main session opens it before citation.
