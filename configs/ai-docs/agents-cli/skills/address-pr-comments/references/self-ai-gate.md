# Open thread eligibility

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
[`/pr-review` footer](../../code-review-pipeline/references/wave5-emit-github.md),
record that provenance. Keep every comment in the history used for the
verdict, clustering and both judges.

Main never resolves or reopens a thread in GitHub. The developer resolves
their threads in GitHub.
