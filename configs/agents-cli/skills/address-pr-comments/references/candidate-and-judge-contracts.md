# Candidate and triage contracts

## Candidates

Save `<run>/candidates.json` as a list with one record per eligible thread:

~~~json
[
  {
    "thread_id": "PRRT_kwDOAbc123",
    "path": "src/widgets/cart.py",
    "line": 42,
    "diff_hunk": "@@ -40,3 +40,4 @@ ...",
    "comments": [
      {
        "id": 1234567,
        "author": "alice",
        "created_at": "2026-01-05T10:00:00Z",
        "url": "https://github.com/acme/widgets/pull/7#discussion_r1234567",
        "body": "Should this retry on a timeout?"
      }
    ]
  }
]
~~~

Use `fullDatabaseId` as returned for comment `id` when present. Fall back
to the legacy `databaseId`, then to the GraphQL `id`.
Keep the original body and all history in chronological order. Use `null` for
the deleted account's login. Carry the metadata and provenance into the
verdict even where comment paths or lines are outdated.

## Fresh triage reviewer

In `--auto` mode, spawn a fresh read-only `reviewer` using the Opus high
(Claude Code) or Astra high (Codex) pin. Pass the exact verdict path first,
then the candidate JSON, PR diff, pinned head and checkout location. Ask it
to rule once on every eligible thread, considering what the developer said in
the thread, what other participants said later, and the code at that head.

| Ruling | Meaning | Required text |
|---|---|---|
| `AI!` | The proposed change is correct and in scope for this batch | Concrete instruction |
| `none` | The thread needs an answer or a reason to decline | PT-BR reply grounded in code or thread evidence |
| `AI?` | Only the developer can resolve the remaining decision | PT-BR question with evidence and the recommended option |

The reviewer returns the JSON object in its response. Main saves it as
`<run>/judge-rulings.json`. Each thread ID appears exactly once. Each entry
has `ruling`, nonempty `text` and nonempty `evidence` containing independently
checkable `path:line` locations, links or commit SHAs. Main runs the existing
coverage checker before applying the marks.

~~~json
{
  "PRRT_kwDOAbc123": {
    "ruling": "AI!",
    "text": "Retry the cart fetch once on a timeout.",
    "evidence": ["src/widgets/cart.py:42"]
  }
}
~~~

The reviewer reads files and returns judgment. Main owns marks, worker
handoffs and publication.
