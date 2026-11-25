# Clustering, ranking, and proposing PR-comment replies

Executed only by the subagent [`address-pr-comments/SKILL.md`](../SKILL.md) dispatches for its marks pass, and by the auto-solve cluster pass in `auto-solve-judge.md`. The first pass, which fetches and writes the verdict file, never reads it: that part is `fetch-cluster-propose.md`.

Run the subsections in file order over the items 3e kept.

## 3f. Cluster, rank, propose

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

### PR-wide sweep (`apply` clusters)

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

## 3g. Emit the proposal block

Return this block as your final message - one `### Cluster N` section per cluster, nothing else. Main cannot ask follow-ups, so fill every field unambiguously.

```
## PR <n> - <total> candidate comments in <K> clusters

### Cluster 1: <short title> [action: apply]
- Files: src/auth/login.ts, src/auth/session.ts
- Threads: PRRT_kwDOAbc123, PRRT_kwDOAbc456
- Planned change: <one-line synthesis of the developer's `AI!` mark's promised fix>
- Rule: <the general rule behind the mark, applied PR-wide>
- Sites:
  - src/auth/login.ts:44 - `limit(req)` → `limit(req, user)`
  - src/auth/session.ts:118 - read the user from the session, pass it to `limit`
- Comments:
  - [c12345] (alice) src/auth/login.ts:42 - "the rate limit should also..."
    <url>
  - [c12389] (yours) src/auth/login.ts:44 - "<what you wrote>"
    <url>

### Dropped as already answered
N. <html_url> - "<first ~60 chars of ME's latest comment>"
```

Omit the `Dropped as already answered` section when the gate dropped nothing as already answered.

A comment's own `AI!:`/`AI?:`/`AI:` start sets no kind and makes no `apply` cluster; only the developer's mark in the verdict file does (`../../address-verdicts/references/mark-grammar.md`).

The proposal carries no answer and no concern: main composes an `AI?` answer and any `AI!` challenge in SKILL.md's step 5, from the verdict file's marks.

Top-level comments use `(top-level)` in `Files`; self-authored ones are labeled `(yours)`.

`Threads` lists each distinct `thread_id` in the cluster **once**, as the reply-target list. Omit the line for a cluster with no inline comments.

`Planned change`, `Rule`, and `Sites` appear only on `apply` clusters, built from `[AI!]` marks alone - an `answer` cluster has none, and an `[AI?]` mark is never swept.
