# Reply Patterns: templates, signature, and observed behaviors

Step 9's reply templates by action and the signature rule, plus the real user edits that justify them. The reply loop, the `gh api` call per reply-target kind, traces, and pending and failed replies are in [`reply-posting-and-pending.md`](reply-posting-and-pending.md), which only main reads when posting.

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
