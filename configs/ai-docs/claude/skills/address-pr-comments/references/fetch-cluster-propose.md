# Fetching, filtering, clustering, ranking, and proposing PR-comment replies

Executed only by the subagent [`address-pr-comments/SKILL.md`](../SKILL.md) dispatches - main never reads this file. Run the subsections in order for your dispatch prompt's PR and filters.

When the prompt names an auto-solve pass, run only the subsections it names, plus the pass's section of `references/auto-solve-judge.md`.

### 3a. Inline review comments via GraphQL (need `isResolved`)

Query: `references/queries.graphql`. Invoke via:

```bash
gh api graphql -f query='...' -F owner="$OWNER" -F repo="$REPO" -F n=<n>
```

Keep every thread, resolved ones included, with all its comments and its `isResolved` value, so 3d can check a resolved thread for this skill's signed reply. Flatten the comments inside.

Read every page before 3d: follow `pageInfo` on `reviewThreads`, then on each thread whose `comments` has `hasNextPage` (the query file's second query). A thread's last comment is its last page's last node, never the first page's.

- A failed or partial fetch stops the run here: a non-2xx response (a 401 included), or any page that fails.
  - Exit with an error naming `<OWNER_REPO>#<n>`, before 3d converts anything.

  - Write no verdict file, no outcome record and no reply.
    - Why: a missing page hides a thread or a developer's answer, so converting from the rest would raise findings that are already answered.

### 3b. Top-level conversation comments via REST (no resolved concept)

```bash
gh api --paginate repos/$OWNER_REPO/issues/<n>/comments
```

Always open; include all of them. `--paginate` is required, since REST returns 30 per page; a failed page stops the run per 3a.

### 3c. Review summary bodies via REST

```bash
gh api --paginate repos/$OWNER_REPO/pulls/<n>/reviews
```

Include each review's `body` (when non-empty) plus its `state` - `state` feeds the rank rule below.

### 3d. Self-AI gate (always applied, before user filters)

Read `~/.claude/skills/address-pr-comments/references/self-ai-gate.md` and apply its gate before 3e. It drops items that are resolved with a signed reply of this skill's in them, already answered, or pr-review's guide comment. It sets no marker: a comment's own AI mark leaves its finding unmarked.

### 3e. Apply user filters

`by <logins>` matches **ownership**, not participation; the unit differs by source (table: `../SKILL.md#usage`). Inline `by` jq pattern: `references/reply-patterns.md`.

- **inline threads** - keep the thread iff `comments[0].author.login ∈ {logins}`. When kept, **include all comments in the thread**.

- **top-level comments** - keep where `user.login ∈ {logins}`.

- **review-summary bodies** - keep where the review's `user.login ∈ {logins}`.

`in <paths>` - keep where `path` starts-with any of the paths (folder match) or equals it (file match).

- Top-level/review-summary comments have no `path` and are kept only if **no** `in` filter was given.

If nothing remains after filtering, report and stop.

- An auto-solve fetch pass never stops here; see `auto-solve-judge.md` "Fetch pass".

### 3f. Cluster, rank, propose

Load `code-review-pipeline/references/review-principles.md` first - it governs severity, drop framing, and actionable calls.

Comment fields: id, author, body, path, line, diffHunk, url, source (`"inline"`/`"top-level"`/`"review-summary"`), state (review-summary only), is_self, original_commit (inline only, the comment's `originalCommit.oid`).

Inline comments carry one more: `thread_id`, the thread's `PRRT_...` node id from 3a, repeated on each comment of that thread.

- Semantic-cluster: group comments addressing one logical change. Same-file is a hint; cross-file comments can share a cluster.
- Rank: severity (CHANGES_REQUESTED > general > nit) → cluster size → file recency (most recent first).
- Default action per cluster:
  - `apply` if the developer's `[AI!]` mark in the verdict file covers one of its findings.
  - `answer` otherwise: no comment's own text makes a cluster `apply`.
  - Never default to `drop` - a drop only comes out of the debate in SKILL.md.

- For `apply` clusters, synthesize a one-line **Planned change** - the concrete edit that resolves the developer's `[AI!]` mark. Paraphrase or quote that mark's own wording; don't invent scope it didn't state.

#### PR-wide sweep (`apply` clusters)

An `AI!` mark is a rule for the whole PR, not a fix for the one line it sits on. So per `apply` cluster:

1. Write the mark's general rule as a one-line `Rule:` - the class of problem, not this one line.

   The user corrects an over- or under-reaching rule in the debate, before any edit.

2. Run `gh pr diff <n>` once per run, shared by every cluster. The sweep universe is exactly its added lines: lines starting with `+`, minus the `+++` file headers.

3. Untouched code stays out of the sweep and the proposal.

4. The `in` filter narrows which comments become candidates, never the sweep universe.

5. Match every added line against the rule. List each match under `Sites:` as `path:line`, commented lines included.

6. Read a file only to build a site's preview, never to widen the sweep.

7. A note local by nature (renaming one symbol) still gets the explicit `Sites: commented lines only (local fix)`.

8. A line matching several clusters' rules belongs to the highest-ranked one; each other cluster lists it as `path:line (in Cluster N)` and leaves it alone.

9. Give each site a preview: `before → after` when both sides fit on one line each, otherwise 1-3 lines of pseudocode.

### 3g. Emit the proposal block

Return this block as your final message - one `### Cluster N` section per cluster, nothing else. Main cannot ask follow-ups, so fill every field unambiguously.

```
## PR <n> - <total> candidate comments in <K> clusters

### Cluster 1: <short title> [action: apply]
- Files: src/auth/login.ts, src/auth/session.ts
- Threads: PRRT_kwDOAbc123, PRRT_kwDOAbc456
- Planned change: <one-line synthesis of the `AI!` note's promised fix>
- Rule: <the general rule behind the note, applied PR-wide>
- Sites:
  - src/auth/login.ts:44 - `limit(req)` → `limit(req, user)`
  - src/auth/session.ts:118 - read the user from the session, pass it to `limit`
- Comments:
  - [c12345] (alice) src/auth/login.ts:42 - "the rate limit should also..."
    <url>
  - [c12389] (yours) src/auth/login.ts:44 - "AI!: <what you wrote>"
    <url>
    Concern: <optional - why the developer's `[AI!]` mark looks wrong, e.g. rate-limit lives in the gateway, not the app>
  - [c12401] (yours) src/auth/login.ts:60 - "AI?: <what you asked>"
    <url>
    Draft answer: <answer to the user's `[AI?]` mark, in English, with path:line evidence>

### Dropped as already answered
N. <html_url> - "<first ~60 chars of ME's latest marked note>"
```

Omit the `Dropped as already answered` section when the gate dropped nothing as already answered.

A comment's own `AI!:`/`AI?:`/`AI:` start sets no kind and makes no `apply` cluster; only the developer's mark in the verdict file does (`../../address-verdicts/references/mark-grammar.md`).

An `[AI?]` mark carries a `Draft answer` - never a GitHub reply, which is composed later.

An `[AI!]` mark that looks wrong or over-reaching carries a `Concern:` naming the evidence, which seeds SKILL.md's step 5 challenge; omit it otherwise.

Top-level comments use `(top-level)` in `Files`; self-authored ones are labeled `(yours)`.

`Threads` lists each distinct `thread_id` in the cluster **once**, as the reply-target list. Omit the line for a cluster with no inline comments.

`Planned change`, `Rule`, and `Sites` appear only on `apply` clusters, built from `[AI!]` marks alone - an `answer` cluster has none, and an `[AI?]` mark is never swept.

### 3h. Write the verdict file

Once 3f has grouped the items 3d kept, write one verdict file of findings, in the finding format `quality-gate` writes, into the current directory.

- Every unresolved thread, and every top-level comment or review summary 3d kept, lands in exactly one finding.
  - A resolved thread with no signed reply of this skill's lands in one too, as 3d lets it through.

- Each finding names its raiser: the first comment's author login, or `pr-review` when the comment carries pr-review's footer `gerado por IA, revisado pelo usuário`.
  - Why: pr-review posts under the developer's own login, so the login alone would name the developer.

  - The developer's own comment with no such footer makes a developer-raised finding, named by the developer's login (`ME`).

- Each finding lists its source threads: the `thread_id` of every inline thread grouped into it, and the `html_url` of every top-level comment grouped into it.

- A finding carries no mark, whatever its comment says.
  - A comment that starts with `AI!:`, `AI?:` or `AI:` keeps its full text in the finding, mark included.

  - Why: only the developer marks a finding, in this verdict file, so a mark found in a comment would decide for the developer.

- A thread the developer replied on, opened by someone else, keeps each developer reply as context in that thread's finding.
  - Quote every such reply in its thread order.

- A comment too thin to make a good finding (`why?`, `?`, `hmm`) gets what you learned from the code it sits on.
  - Read the code at the comment's `path` and `line` at HEAD, and write what that code does and what the comment questions.

  - Write no mark, assessment or suggested outcome beside it.

  - When the code is gone at HEAD (file deleted, or the line no longer there), say so in the finding and name the comment's `originalCommit.oid`.

The marks the findings may carry and the outcome record are in `../../address-verdicts/references/mark-grammar.md` and `../../address-verdicts/references/outcome-record.md`.
