---
name: select-review-threads
description: Fetch or reuse a pinned PR review snapshot and verify eligible threads, histories, exclusions and trust scope. Return saved paths or check one thread for changes.
user-invocable: false
---

# Select review threads

Accept the repo, PR, pinned head, authenticated login, opening-author or path filters and a caller-supplied run directory.
Reuse a snapshot by path if it covers the same PR, head and source revision. Fetch a fresh snapshot when the caller has none.

Use [gh-cli-usage](../gh-cli-usage/SKILL.md) and the named [GraphQL operations](references/queries.graphql). Discover every thread before fetching all pages of each open thread's history.
Skip bodies for threads resolved during discovery or history fetch. Restart when the head changes. Stop on errors, missing fields or incomplete or inconsistent pagination.

Save the complete response in `<run>/gql.json`. Flatten pages under `.data.repository.pullRequest.reviewThreads`, mark complete connections with `pageInfo.hasNextPage: false`, and order comments by creation time, preserving page order on ties.

Apply `by` to the opening author's login and `in` to file path prefixes.
Combine supplied filters. Write all eligible threads with full ordered
histories to `<run>/eligible.json`. Check them with
`check-auto-solve-fetch-candidates.py --threads <snapshot> --candidates <selected> --me <login> --signed-replies-json`,
forwarding the supplied filters. Return diagnostics on failure. The JSON
output lists each filtered open thread with a verified latest signed reply,
its reply URL and its state (`answered`, `awaiting_author_decision`, or
`legacy_signed_reply`).

Return the verified selection and snapshot paths, the snapshot's SHA-256, repo,
PR, head, login, filters, signed reply states and author provenance. For
unattended watches return the trusted subset of candidates and signed reply
states. A trusted opening author is the authenticated user, an owner, member,
collaborator, or a verified repository-installed bot. Record exclusions with
their URLs and reasons. The empty set is valid.

To check whether a thread has changed, check its resolution first. If open, fetch every page of its current history.
Compare the ordered IDs, authors, timestamps and bodies to the supplied snapshot. Return changed, unchanged, resolved or incomplete.
Changes to the conversation invalidate the judgment even if the PR head is unchanged.

Consider open GitHub inline review threads. Top-level comments and review
summaries are outside this fetch, including review guides. Skip resolved
threads before fetching their comment bodies.

A verified signed reply follows the opening comment, has substantive text,
comes from the authenticated GitHub account, and ends with one of these
signatures.

~~~text
_via Claude Code (`address-pr-comments`)_
_via Codex (`address-pr-comments`)_
_via Claude Code (`address-pr-comments --auto`, juiz automático)_
_via Codex (`address-pr-comments --auto`, juiz automático)_
~~~

A signature quoted within a body, a signature from another account or a
`Trace:` line alone leaves the thread eligible. A newer comment by any author
makes the thread eligible again. A signed opening comment alone is not a reply.

Classify the nonblank line immediately above the signature. The
`<!-- address-pr-comments: final-answer -->` marker identifies an answer.
The `<!-- address-pr-comments: awaiting-author-decision -->` marker
identifies a pending decision. A signed reply without either marker is
legacy. Return its state separately so the caller can read the conversation
and determine whether the reply answered it. The next comment makes the
thread eligible again. A resolved thread needs no follow-up.

Attribute unsigned replies from the authenticated account to the developer.
When that account's comment has a recognized AI footer, such as the
signature produced by [pr-review](../pr-review/SKILL.md),
record that provenance. Keep every comment in the history used for the
verdict, clustering and both judges.

Main never resolves or reopens a thread in GitHub. The developer resolves
their threads in GitHub.
