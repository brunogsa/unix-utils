---
name: select-review-threads
description: Return eligible open PR review threads, exclusion reasons, full histories and author provenance. Reads a prepared snapshot and writes the requested selection file.
user-invocable: false
---

# Select review threads

Accept complete paginated discovery and histories, the authenticated login,
and optional opening-author or file-prefix filters. Reject incomplete input.
Return selected thread IDs with all comments in order and an exclusion reason
for other threads. Verify the caller's selection file with the harness command
`check-auto-solve-fetch-candidates.py --threads <snapshot> --candidates <selected> --me <login>`,
forwarding the supplied author and path filters.

For an unattended watch, restrict this verified selection to threads opened
by the authenticated user, an owner, member, collaborator, or a verified
repository-installed bot. Bind the returned allowlist to the repo, PR and
head. Report missing trust evidence as an exclusion.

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
