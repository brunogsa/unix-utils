# Work sources - per-source gathering for the calendar review

Read by the one subagent dispatched per source in Step 1.2 of `SKILL.md`. Main never needs this file.

Every source is **read-only**: never post, react, comment, transition, share, or edit anything in Slack, Linear, Jira, GitHub or Google Drive.

## Shared rules for every source

- Check your source's tools first: ToolSearch for MCP tools, `gh auth status` for GitHub, `jira-validate-env` for Jira. If none work, return "unavailable: <reason>" and stop.
  - Why: the Slack and Linear tools are deferred, so main cannot tell from outside whether they exist.

- Dates are `YYYY-MM-DD` and the range is inclusive at both ends; a tool filter that means "after" or "before" needs the start or the end+1 day.

- Stop at 50 turns. If you run short, write what you have and say in the Coverage line which days or items were not covered.
  - Why: a subagent that hits the 64-turn cap loses everything it gathered.

- Save every raw tool result to `<scratchpad>/brag-sources/raw/<source>-<n>.json` verbatim, then compute counts and lists with a python script.
  - Why: a past run hand-typed Linear rows into a script and got ids wrong; raw files let main re-check a row.

- Paginate until the source says there is no next page; never stop at the first page.
  - Why: a past run sampled 20 Slack results per week and missed most of the user's messages.

- Bucket every item by the day it happened (merged, completed, posted), not by when it was last updated.
  - Why: bulk edits (a team-wide status sweep) touch many items on one day and fake a burst of work.

- Record the user's role per item: author, reviewer, assignee, creator, commenter, or mentioned.
  - Why: main must not credit the user with work an artifact shows someone else did.

- Write leads, not conclusions: what the artifact literally shows, with its link. No "led", "drove", "owned", no impact claims.
  - Why: a past digest's "candidate brag items" were already inflated, and main had to re-verify every one.

## Output file

Write `<scratchpad>/brag-sources/<source>.md` in this shape, newest day last:

```markdown
# <Source> - <start> to <end>

Coverage: <what was queried, page count, anything skipped or rate-limited>

## YYYY-MM-DD (Ddd)
- <kind> | <role> | <title or one-line gist> | <link>
```

Return to main only: the coverage line, item counts per day, and anything that failed. Not the item list.

## Slack

Tools: ToolSearch `select:mcp__claude_ai_Slack__slack_search_public_and_private,mcp__claude_ai_Slack__slack_read_thread`. The search tool's description states the logged-in user id; use it as `<ME>`.

- Search the user's own messages one day at a time: `filters: "from:<@ME> on:YYYY-MM-DD"`, `sort: timestamp`, `sort_dir: asc`, following `cursor` to the end.

- Search messages addressed to the user one day at a time: `filters: "<@ME> on:YYYY-MM-DD"` - asks, thanks, and praise land here.

- Read the thread (`slack_read_thread`) before listing any item that looks like a decision, incident, design review, or praise, and quote the decisive line.

- Copy each result's permalink as its link. When a result has none, write the channel id and ts instead of guessing a workspace URL.

- Read at most 15 threads per week, picking the ones with the most replies from the user.

- Skip personal chatter, lunch, and logistics unless it explains an absence (sick, access loss, travel).

## Issue tracker - Linear first, Jira if Linear is absent

Use Linear when its MCP tools load; use Jira only when Linear is not available and `jira-validate-env` succeeds. Report "no tracker" otherwise.

### Linear

Tools: ToolSearch `select:mcp__plugin_linear_linear__list_issues,mcp__plugin_linear_linear__get_issue,mcp__plugin_linear_linear__list_comments`.

- Run `list_issues` twice - `assignee: "me"` and `creator: "me"` - each with `updatedAt: <start>`, `limit: 250`, `includeArchived: true`, and fields `id,title,url,status,statusType,createdAt,completedAt,canceledAt,assignee,createdBy,project,team`.

- When the invocation passed a saved Linear view URL (`/view/...`), also run `list_issues` with `customView: <url>` and the same `updatedAt`.

- A team URL with a `?filter=` parameter is not a saved view. Base64-decode that parameter, and apply its conditions (team, project, label) as `list_issues` filters or in your script.

- Keep an item only when `createdAt`, `completedAt` or `canceledAt` falls in the range; bucket by that date.

- Open `list_comments` only for items completed in range or created by the user, at most 20 items. The comments are where decisions and handoffs show.

### Jira

Tools: the `jira-cli` skill's `query-jira` (load the skill; `source ~/.claude/skills/jira-cli/scripts/jira-utilities.sh`).

- Run `jira-validate-env` first; on failure report "Jira env vars unset" and stop.

- Query `(assignee = currentUser() OR reporter = currentUser()) AND updated >= "<start>" ORDER BY updated ASC` with fields `summary,status,assignee,reporter,created,resolutiondate`.

- Keep an item only when `created` or `resolutiondate` falls in the range; bucket by that date.

## GitHub

Tool: the `gh` CLI. Run `gh api user --jq .login` once and paste the login literally into later commands - never inside `$(...)`.

- Authored and merged in range: `gh search prs --author=@me --merged-at=<start>..<end> --json number,title,repository,url,createdAt,closedAt --limit 200`.

- Authored but opened in range: same with `--created=<start>..<end>` and `state` in `--json`. An unmerged PR is "opened", never "shipped".

- Reviewed candidates: `gh search prs --reviewed-by=@me --updated=<start>..<end> --json number,title,repository,url,author --limit 200`.

- Reviews per candidate PR: `gh api --paginate repos/<owner>/<repo>/pulls/<n>/reviews --jq '[.[]|select(.user.login=="<login>")|{submitted_at,state}]'`.
  - Keep only reviews whose `submitted_at` falls in the range; `--updated` alone counts a PR touched by anyone.

- Open the output file with one counts line per week, computed after that filter: `PRs authored N, merged N, reviewed N (N review submissions)`. The retro copies this line as is.

- Narrow with `--repo <owner/repo>` or `--owner <org>` when the invocation names them.

- The search API allows 30 requests per minute; on a rate-limit error wait for the reset and resume from the saved raw files, never re-run finished calls.

## Google Drive

Tools: ToolSearch `select:mcp__claude_ai_Google_Drive__search_files,mcp__claude_ai_Google_Drive__list_file_revisions,mcp__claude_ai_Google_Drive__get_file_metadata`.

Times in queries are RFC 3339 with the user's UTC offset, e.g. `2026-11-09T00:00:00-03:00`.

- Created in range: `search_files` with `creator = 'me' and createdTime >= '<start>' and createdTime < '<end+1>'`, restricted to the three types below.

- Possibly edited in range: `search_files` with `'me' in writers and modifiedTime >= '<start>'` and the same types.
  - Why no upper bound: `modifiedTime` is the last edit by anyone, so a later edit by a colleague would hide the user's in-range edit.

- Types clause for both: `(mimeType = 'application/vnd.google-apps.document' or mimeType = 'application/vnd.google-apps.spreadsheet' or mimeType = 'application/vnd.google-apps.presentation')`.

- Pass `excludeContentSnippets: true` and `includeRichMetadata: true`, and follow `nextPageToken` to the end.

- For each edited candidate, at most 40 files, call `list_file_revisions` and keep the file only when a revision inside the range is by the user.
  - If revisions do not name who made them, list the file as "edited, author unknown".

- Add a `folder` clause (`'<folderId>' in ancestors`) when the invocation names a Drive folder.

- Each lead line names the doc type, its title, the days the user created or edited it, and its link. Do not read the content; main opens it before citing it.
