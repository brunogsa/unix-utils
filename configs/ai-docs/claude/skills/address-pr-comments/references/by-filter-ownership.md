# The `by` filter: ownership rationale and jq query

Read only when applying a `by <logins>` filter to inline threads. The unit `by` matches for each source is in `../SKILL.md#usage`.

## Ownership rationale (inline threads)

`by <logins>` filters by thread-opener, not by participation:

- Why: the thread-opener raises the concern; replies are participation.
- Filtering by participation would surface threads the user only answered in (not theirs to address). Thread-opener matches the "my comments" mental model.

## jq ownership query

For an inline-thread filter on author "alice":

```bash
jq --arg author "alice" '
  [.data.repository.pullRequest.reviewThreads.nodes[]
    | select(.comments.nodes[0].author.login == $author)
  ]' inline.json
```

`select(.comments.nodes[0].author.login == ...)` is the ownership check - `nodes[0]` is the thread-opener.

## Reuse note (fetch primitives)

This skill duplicates `gh api` fetch primitives from `improve-from-user`'s PR-comments mode intentionally - that flow uses REST only; this one needs GraphQL for `isResolved`.
