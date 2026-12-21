---
name: select-review-threads
description: Fetch or reuse a pinned PR review snapshot and verify eligible threads, histories, exclusions and trust scope. Return saved paths or check one thread for changes.
user-invocable: false
---

# Select review threads

Accept the repository, PR, fixed head commit, signed-in user’s login, filters for the opening author or file path, and the caller’s run directory.

Reuse a saved snapshot by path if the PR, head and source revision match. Fetch a new snapshot when the caller has none.

Use [gh-cli-usage](../gh-cli-usage/SKILL.md) and the named [GraphQL operations](references/queries.graphql). Find every thread before fetching every page of each open thread's history.

Skip comment bodies if a thread is resolved during either step. Restart if the head changes. Stop on errors, missing fields or incomplete or inconsistent pagination.

Save the full response in `<run>/gql.json`. Combine pages under `.data.repository.pullRequest.reviewThreads` and mark complete connections with `pageInfo.hasNextPage: false`. Sort comments by creation time, keeping page order for ties.

Apply `by` to the opening author's login and `in` to file path prefixes. Combine the supplied filters. Save all eligible threads and their full ordered histories to `<run>/eligible.json`.

Check them with `check-auto-solve-fetch-candidates.py --threads <snapshot> --candidates <selected> --me <login> --signed-replies-json` and pass the same filters. Return diagnostics on failure.

For each filtered open thread with a verified latest signed reply, the JSON lists the thread, reply URL and state (`answered`, `awaiting_author_decision` or `legacy_signed_reply`).

Return the verified selection and snapshot paths, snapshot SHA-256, repo, PR, head, login, filters, signed reply states and evidence of authorship.

For unattended watches, return only trusted candidates and their signed reply states.

Trust the opening author if they are the authenticated user, an owner, member, collaborator or verified bot installed on the repository.

Record each exclusion with its URL and reason. An empty result is valid.

To see whether a thread changed, first check whether it is resolved. If open, fetch every page of its current history.

Compare the ordered IDs, authors, timestamps and bodies with the supplied snapshot. Return changed, unchanged, resolved or incomplete.

A change to the conversation invalidates the judgment even when the PR head stays the same.

Fetch only open GitHub inline review threads. Skip resolved threads before fetching comment bodies. Exclude top-level comments and review summaries, including review guides.

A verified signed reply follows the opening comment, says something substantive, comes from the authenticated GitHub account and ends with one of these signatures.

~~~text
_via Claude Code (`address-pr-comments`)_
_via Codex (`address-pr-comments`)_
_via Claude Code (`address-pr-comments --auto`, juiz automático)_
_via Codex (`address-pr-comments --auto`, juiz automático)_
~~~

The thread stays eligible if someone quotes a signature, another account signs, or the reply contains only a `Trace:` line. Signing the opening comment alone does not count as a reply.

A newer comment by any author makes the thread eligible again.

Check the nonblank line immediately above the signature. The `<!-- address-pr-comments: final-answer -->` marker identifies an answer. The `<!-- address-pr-comments: awaiting-author-decision -->` marker identifies a pending decision.

Treat a signed reply without either marker as legacy. Return that state separately so the caller can read the conversation and decide whether the reply answered it.

The next comment makes the thread eligible again. A resolved thread needs no follow-up.

Attribute unsigned replies from the authenticated account to the developer. If a comment from that account has a recognized AI footer, such as the signature from [pr-review](../pr-review/SKILL.md), record its source.

Keep the full comment history for the verdict, clustering and both judges.

The main session never resolves or reopens a GitHub thread. The developer resolves their own threads on GitHub.
