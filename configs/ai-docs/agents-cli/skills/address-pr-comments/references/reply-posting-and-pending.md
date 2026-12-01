# Reply posting: loop, API calls, traces, and pending replies

Step 9's reply loop and mechanics - the `gh api` call per reply-target kind, traces, and pending and failed replies. The templates and the signature rule are in [`reply-patterns.md`](reply-patterns.md).

## Reply loop

Post one reply per target with accepted verification for its current inputs. Skip explicit no-reply decisions and hold targets with unresolved verification or missing proof. A failed push or halted gate holds the entire batch.

Re-read the source before posting. A newer incoming comment holds the reply under "Pending replies". For a reply-only batch, hold replies if the current PR head differs from the reviewed PR head. Keep a cluster open while any of its targets are held.

The posting destination is one thread, top-level comment or review summary. Each
distinct answer verified for a thread posts to that thread once. Multiple source
comments with one planned answer share one reply.

A finding the developer left unmarked is no reply target: it gets no reply, its record reads `SKIPPED (user skipped it)` per `../../address-verdicts/references/outcome-severity-and-unselected.md`, and step 10 names it.

On a `gh api` failure, retry once, then follow "Failed and undeliverable replies" below - the loop never stops.

Once a cluster's last reply posts, or the plan marked it "no reply", mark its `[Task]` and any open sub-steps done.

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

## Traces

Every reply carries one trace line directly above the signature (or at the end of a dictated, unsigned reply):

```
Trace: <KIND> - re: <html_url of the comment this reply answers>
```

- `<KIND>` is `APPLIED`, `SKIPPED` or `INVALID`, the kind of the finding's outcome line in the verdict file.
  - Why: the next run reads it to tell which outcome a thread already heard.

- The trace names the source comment recorded for that verified reply.
  A top-level comment or review summary names itself.

  - Why: a teammate may comment after a traced reply, and the trace must name the comment this finding came from.

- A finding the judge closed for an `AI?:` posts on each source thread.
  - The reply carries its outcome line and evidence, rendered per "Answer replies, all kinds" in `reply-patterns.md`.

## Pending replies

A finding is pending when its verdict-file outcome line has no matching trace on its source thread and its reply is neither undeliverable nor `SKIPPED (user skipped it)`. A later run verifies pending replies even when it applies nothing.

- Build the reply from the verdict-file outcome line and its evidence, never from the outcome record or the learning queue.
  - Why: the learning step may have consumed the record, or its day file may be pruned, and the outcome line alone still stands.

- Apply nothing and write no record for it: the finding already has its one final record.

- Post an `APPLIED` finding's reply only once the remote PR branch holds its commit: `git fetch origin <branch>`, then `git merge-base --is-ancestor <sha> origin/<branch>`.
  - Why: a reply linking a commit the remote lacks points the reviewer at nothing.

- Post no reply of any kind when step 8's push failed, and name the push outcome in step 10.

- A finding with a later outcome line (the developer reopened it) is pending for that kind, since the earlier trace names a different kind.

- Hold a finding's reply if an incoming comment beyond its `Captured through`
  time is missing from its fresh verification inputs. Re-read the thread right
  before posting.
  - A held reply stays pending and is not undeliverable.

  - The next run makes a new finding from that comment (`fetch-cluster-propose.md` 3h).
    Include the new comment when verifying the held reply. Keep the earlier
    reply's answered-comment ID and trace.
  - Why: a teammate who commented during the pause must not receive a reply that never saw their comment.

## Failed and undeliverable replies

- On a 5xx, a 429, a network drop, or a 401 or 403, the reply stays pending and the loop posts the rest.
  - Keep its `[Task]` open and list it with its target URL under step 10's pending replies.

- On any other 4xx, the reply is undeliverable and is never posted again.
  - Write `Reply: UNDELIVERABLE (<status>)` directly below the finding's outcome line in the verdict file.

  - Report the finding and status, and keep its record.
  - Why: a deleted thread never accepts the reply, so retrying every run posts nothing and hides the finding.
