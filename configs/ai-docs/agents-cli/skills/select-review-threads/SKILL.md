---
name: select-review-threads
description: Fetch or reuse a pinned PR review snapshot and verify eligible threads, histories, exclusions and trust scope. Return saved paths or check one thread for changes.
user-invocable: false
---

# Select review threads

Accept repo, PR, pinned head, authenticated login, opening-author or path filters and a caller-supplied run directory. Fetch a fresh snapshot when the caller has none. A prepared snapshot from the same PR, head and source revision can be passed by path.

Use [gh-cli-usage](../gh-cli-usage/SKILL.md) and the named [GraphQL operations](references/queries.graphql). Discover every thread before fetching all pages of each open thread's history. Skip bodies for threads resolved during discovery or history fetch. Restart when the head changes. Stop on errors, missing fields or incomplete or inconsistent pagination.

Save the complete response in `<run>/gql.json`. Flatten pages under `.data.repository.pullRequest.reviewThreads`, mark complete connections with `pageInfo.hasNextPage: false`, and order comments by creation time, preserving page order on ties.

Apply `by` to the opening author's login and `in` to file path prefixes. Combine supplied filters. Write all eligible threads with full ordered histories to `<run>/eligible.json`. Check it once with the harness command `check-auto-solve-fetch-candidates.py --threads <snapshot> --candidates <selected> --me <login>`, forwarding the supplied filters. Return diagnostics on failure.

Return the verified selection and snapshot paths, the snapshot's SHA-256, repo, PR, head, login, filters, excluded IDs with reasons, and author provenance. For unattended watches return the trusted subset separately. A trusted opening author is the authenticated user, an owner, member, collaborator, or a verified repository-installed bot. Record missing trust evidence as an exclusion. The empty set is valid.

For a freshness check of one target, check its resolution first. If open, page its full current history and compare the ordered IDs, authors, timestamps and bodies to the supplied snapshot. Return changed, unchanged, resolved or incomplete. A changed conversation invalidates its judgment even when the PR head has stayed fixed.

Consider open GitHub inline review threads. Top-level comments and review
summaries are outside this fetch, including review guides. Skip resolved
threads before fetching their comment bodies.

An open thread is answered when its newest comment is from the authenticated
GitHub account and its last nonblank line is one of these signatures:

~~~text
_via Claude Code (`address-pr-comments`)_
_via Codex (`address-pr-comments`)_
_via Claude Code (`address-pr-comments --auto`, juiz automático)_
_via Codex (`address-pr-comments --auto`, juiz automático)_
~~~

A signature quoted within a body, a signature from another account or a
`Trace:` line alone leaves the thread eligible. A newer comment by any author
makes the thread eligible again.

Attribute unsigned replies from the authenticated account to the developer.
When that account's comment has a recognized AI footer, such as the
signature produced by [pr-review](../pr-review/SKILL.md),
record that provenance. Keep every comment in the history used for the
verdict, clustering and both judges.

Main never resolves or reopens a thread in GitHub. The developer resolves
their threads in GitHub.
