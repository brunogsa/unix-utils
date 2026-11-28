# Fetching, filtering, and writing the verdict file for PR comments

Executed only by the subagent [`address-pr-comments/SKILL.md`](../SKILL.md) dispatches - main never reads this file. Run the subsections your dispatch prompt names, in file order.

Clustering, ranking and the proposal block (3f-3g) are in [`cluster-and-propose.md`](cluster-and-propose.md); read it only when the prompt names 3f or 3g.

When the prompt names an auto-solve pass, run only the subsections it names, plus the pass's section of `references/auto-solve-judge.md`.

## 3a. Inline review comments via GraphQL (need `isResolved`)

Query: `references/queries.graphql`. Invoke via:

```bash
gh api graphql -f query='...' -F owner="$OWNER" -F repo="$REPO" -F n=<n>
```

Keep every thread, resolved ones included, with all its comments and its `isResolved` value, so 3d can check a resolved thread for this skill's signed reply. Flatten the comments inside.

Read every page before 3d: follow `pageInfo` on `reviewThreads`, then on each thread whose `comments` has `hasNextPage` (the query file's second query). A thread's last comment is its last page's last node, never the first page's.

- A failed or partial fetch stops the run here: a non-2xx response (a 401 included), or any page that fails.
  - Exit with an error naming `<OWNER_REPO>#<n>`, before 3d converts anything.

  - Write no verdict file, no outcome record and no reply.
    - Why: a missing page hides an answer, so findings already answered would be raised.

## 3b. Top-level conversation comments via REST (no resolved concept)

```bash
gh api --paginate repos/$OWNER_REPO/issues/<n>/comments
```

Always open; include all of them. `--paginate` is required, since REST returns 30 per page; a failed page stops the run per 3a.

## 3c. Review summary bodies via REST

```bash
gh api --paginate repos/$OWNER_REPO/pulls/<n>/reviews
```

Include each review's `body` (when non-empty) plus its `state` - `state` feeds the rank rule in `cluster-and-propose.md`.

## 3d. Self-AI gate (always applied, before user filters)

Read `~/.claude/skills/address-pr-comments/references/self-ai-gate.md` and apply its gate before 3e. It sets no marker: a comment's own AI mark leaves its finding unmarked.

## 3e. Apply user filters

`by <logins>` matches **ownership**, not participation; the unit differs by source (table: `../SKILL.md#usage`). Inline `by` jq pattern: `references/by-filter-ownership.md`.

- **inline threads** - keep the thread iff `comments[0].author.login ∈ {logins}`. When kept, **include all comments in the thread**.

- **top-level comments** - keep where `user.login ∈ {logins}`.

- **review-summary bodies** - keep where the review's `user.login ∈ {logins}`.

`in <paths>` - keep where `path` starts-with any of the paths (folder match) or equals it (file match).

- Top-level/review-summary comments have no `path` and are kept only if **no** `in` filter was given.

If nothing remains after filtering, report and stop.

- An auto-solve fetch pass never stops here; see `auto-solve-judge.md` "Fetch pass".

## 3h. Write the verdict file

Once 3e has kept its items, write one verdict file of findings, in the finding format `quality-gate` writes, into the current directory. The SKILL.md run stops after it, for the developer's marks.

The file is named `verdict_pr-comments_<branch>_<YYYY-MM-DD_HH:MM>.md`, in the same `verdict_<lens>_<branch>_<timestamp>` shape the lens files use (`../../address-verdicts/references/locate-lens-files.md`), but `/address-verdicts` does not glob it, so this skill applies the file's findings itself: `<branch>` is the PR's head branch with each `/` turned into `-`.

Its first line is `# address-pr-comments: <head branch> vs <base branch> (<OWNER_REPO>#<n>)`, the shape `../../address-verdicts/references/stack-mode.md` reads a file's branch from.

- A re-run for the same PR finds its file with `ls -t verdict_pr-comments_<branch>_*.md`, keeps the files whose first line names `<OWNER_REPO>#<n>`, and takes the newest by modification time.
  - Why: a branch can host another PR over time, so the PR on the first line decides.

  - Add new findings to that file; never write a second file for the PR.

- Every finding records `Captured through: <createdAt of the newest comment it holds, UTC Z>`.

- Reuse an earlier finding, never convert its thread again, when its `thread_id` or `html_url` is already a source of a finding in the file.
  - Keep its mark and its outcome line.

  - Why: a re-run must find the developer's marks where written and make no second finding per thread.

- A comment newer than a reused finding's `Captured through` becomes a new finding in the same file, unless it is this skill's own reply (signed or traced, per `self-ai-gate.md`).

- A reused finding recorded `SKIPPED (user skipped it)` on a thread still unanswered stays as it is: no new finding, no reply.
  - A mark the developer writes on it reopens it: the new outcome line goes below the earlier one.

  - Its record supersedes the earlier one, per `supersedes` in `../../address-verdicts/references/outcome-record.md`.

- Every thread, top-level comment or review summary 3d kept lands in exactly one finding, a resolved thread with no signed reply of this skill's included.

- Each finding names its raiser: the first comment's author login, or `pr-review` when the comment carries pr-review's footer `gerado por IA, revisado pelo usuário`.
  - Why: pr-review posts under the developer's login.

  - The developer's own comment with no such footer makes a developer-raised finding, named by the developer's login (`ME`).

- Each finding lists its sources: the `thread_id` of each inline thread and the `html_url` of each top-level comment grouped into it.

- Write each record's `proof_key` as `["gh:<owner>/<repo>:<id>", <position>]`.
  - `<id>` is the REST id (GraphQL `databaseId`) of the thread's first comment, never the GraphQL thread node id; a top-level comment uses its own id.
    - Why: the escape side keys a PR comment by `in_reply_to_id or id`, so only the same id lets the comment's outcome and its escape list as one learning.

  - `<position>` is that comment's 1-based order among the thread's comments the record covers, the count the escape side makes.

  - A finding grouping N threads writes N final records, one per source thread, each with its own thread's key and position.

- A finding carries no mark, whatever its comment says.
  - A comment that starts with `AI!:`, `AI?:` or `AI:` keeps its full text in the finding, mark included.

  - Why: only the developer marks a finding, so a comment's mark would decide for them.

- A thread the developer replied on, opened by someone else, keeps each developer reply as context in that thread's finding.
  - Quote every such reply in its thread order.

- A comment too thin to make a good finding (`why?`, `?`, `hmm`) gets what you learned from the code it sits on.
  - Read the code at the comment's `path` and `line` at HEAD, and write what that code does and what the comment questions.

  - Write no mark, assessment or suggested outcome beside it.

  - When the code is gone at HEAD (file deleted, or the line no longer there), say so in the finding and name the comment's `originalCommit.oid`.

The marks the findings may carry and the outcome record are in `../../address-verdicts/references/mark-grammar.md` and `../../address-verdicts/references/outcome-record.md`.
