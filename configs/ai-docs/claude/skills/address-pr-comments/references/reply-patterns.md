# Reply Patterns: templates, API, and observed behaviors

Step 9's reply loop and mechanics - templates, the `gh api` call per reply-target kind, and the signature rule - plus the real user edits that justify them.

## Reply loop

Post one reply per reply target of every cluster with a planned reply (apply/answer/drop); skip a cluster the plan marked "no reply". Loop, don't batch.

A reply target is one `thread_ids` entry, one top-level comment, or one review-summary body - never a comment inside an inline thread, or the same body posts several times.

On a `gh api` failure, retry once, then skip it, keep its `[Task]` open, and list it in step 10's report - the loop never stops.

Once a cluster's last reply posts, or the plan marked it "no reply", mark its `[Task]` and any open sub-steps done.

## Templates, by action

**Apply** - optional one-word ack + one commit URL per commit of the cluster (the fix verification can add follow-up commits), nothing more. No praise, no re-explaining, no double-anchoring the SHA. When the cluster also holds an `AI?` marker, append that question's answer in the summary format after the commit URL - the commit alone never answers a question.

```
<optional one-word ack> https://github.com/<OWNER_REPO>/pull/<n>/commits/<FULL_SHA>
<one more line like it per further commit of the cluster>

_via Claude Code (`address-pr-comments`)_
```

**Answer** (an `AI?` cluster) - a PT-BR summary written for the reviewer, signed.

**Answer replies, all kinds** - the `AI?`/Answer template, the auto-solve `none` and `AI?` replies, and an Apply reply that appends an answer - are as easy to understand as possible: concise (a no-debate answer is 1-2 sentences), plain words, and evidence a human can check without the AI. Link the evidence, never a bare `path:line`:

- code: `https://github.com/<OWNER_REPO>/blob/<head SHA>/<path>#L<line>`, the permalink to the PR head commit
- a commit SHA: its commit URL
- a doc: its URL

Why: the reviewer reads the reply in GitHub with no checkout, so a bare `path:line` makes them hunt for the code.

```
Bad:  O client já repete a chamada (client.py:88).
Good: O client já repete a chamada uma vez no timeout: https://github.com/acme/widgets/blob/3f9c2a7.../src/widgets/client.py#L88
```

**Drop** (a command dropped in the debate) - the same summary format, explaining why the command was not applied.

**Summary format** for answer and drop, in PT-BR - at most 2 paragraphs of 1-4 sentences each, covering what was decided, what was considered, why, and the consequence for the PR. A reviewer who never saw the debate must be able to act on it.

A no-debate `AI?` answer needs only 1-2 sentences.

```
<paragraph 1: decision and what was considered>

<optional paragraph 2: why, and the consequence>

_via Claude Code (`address-pr-comments`)_
```

When the user dictated the reply text verbatim in the debate, post it as typed, unsigned (see "Signature rule" below):

```
<dictated text>
```

## API call, by reply-target kind

**Inline** - one GraphQL mutation per `thread_id`, mutating a thread rather than a comment so the duplicate-reply mistake is unrepresentable, not merely forbidden:

```bash
gh api graphql -f query='
mutation($tid: ID!, $body: String!) {
  addPullRequestReviewThreadReply(
    input: { pullRequestReviewThreadId: $tid, body: $body }
  ) { comment { url } }
}' -f tid="<thread_id>" -f body="<reply_body>"
```

**Top-level and review-summary** - REST, since GitHub exposes no thread object for either:

| Source | gh command |
|---|---|
| top-level | `gh api -X POST repos/$OWNER_REPO/issues/<n>/comments -f body='@<author> re: <comment_url> - <body>'` |
| review-summary | same as top-level (no per-review reply API) |

That `@<author> re: <link>` prefix pings the commenter and preserves thread context. Both post a fresh comment rather than threading - GitHub's model, not a shortcut; no API threads either kind.

## Signature rule

Every reply Claude wrote carries the AI signature **mandatorily** - `apply`, `drop`, and every answer Claude composed. Only text the user dictated verbatim in the debate carries **none**: it is their reasoning in their own voice, and an AI tag dilutes that ownership (see "Answer replies" below).

The inverse case - a comment addressed to Claude, answered in Claude's own voice - belongs to `gh-answer-claude-mentions`, not here.

Signature literal: `_via Claude Code (`address-pr-comments`)_`. Plain text only - no emoji, same as any posted reply.

## Apply replies - observed deletions

Reviewer wrote what they wrote. Acknowledge it landed, link the proof, move on. Anything more usually gets deleted post-post.

- "Pegada boa - exatamente o cenário..." - unsolicited praise reads as canned-bot empathy.
- "Cobertura adicionada em <sha>: <url>. summarize() reusa o mesmo X, mas sem cenário pinned..." - re-explaining the reviewer's own point is patronizing.

## Apply replies - examples that survived

- `Bem visto. Aplicado em <url>`
- `Cobertura adicionada em <url>`
- `Adicionado em <url>`

Ack is optional - bare URL works.

## Answer replies - signed only when Claude drafted them

Observed: user stripped the AI signature on cluster C3 of PR #2030 for an `answer` reply they wrote themselves.

Tagging a user-written answer as AI-assisted dilutes ownership; the reviewer discounts it. That's why text the user dictated verbatim omits the signature.

A summary Claude composed from the debate is Claude's wording, even once the user closes the debate, so it keeps the signature like any other reply Claude wrote - a reviewer should know which words came from the AI.

## Ownership rationale (inline threads)

`by <logins>` filters by thread-opener, not by participation:

- Why: the thread-opener raises the concern; replies are participation.
- Filtering by participation would surface threads the user only answered in (not theirs to address). Thread-opener matches the "my comments" mental model.

## jq ownership query

For an inline-thread filter on author "alice":

```bash
jq --arg author "alice" '
  [.data.repository.pullRequest.reviewThreads.nodes[]
    | select(.isResolved == false)
    | select(.comments.nodes[0].author.login == $author)
  ]' inline.json
```

`select(.comments.nodes[0].author.login == ...)` is the ownership check - `nodes[0]` is the thread-opener.

## Reuse note (fetch primitives)

This skill duplicates `gh api` fetch primitives from `improve-from-user`'s PR-comments mode intentionally - that flow uses REST only; this one needs GraphQL for `isResolved`.
