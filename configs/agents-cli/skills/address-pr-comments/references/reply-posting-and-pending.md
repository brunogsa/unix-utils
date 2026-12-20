# Publish the proved commits and exact draft

Main publishes from recorded state. The confirmed marks or `--auto` cover
the planned push and replies after the checks pass.

## Before the push

Verify the current branch, local HEAD and saved draft fingerprint against
the final proof. Verify the live PR base and remote head against the
recorded source. Verify each target's live history before publication.
A stale fix source, changed branch or head, unproved work, or failed gate
holds the entire push. A stale reply-only target is held independently.

Apply the [GitHub Markdown submission checks](../../gh-cli-usage/SKILL.md) to each exact authored reply body before presenting the draft for approval. Hold a reply if the check fails again after any edit.

If the run created commits, push the exact proved commit once with
`git push <HEAD_REMOTE> '<VERIFIED_HEAD>^{commit}:refs/heads/<PR_HEAD_BRANCH>'`
using literal values. Use `origin` when it is the original PR head repository.
In a watch, verify the remote matches the head repository and ref supplied by
the watch, including for a fork. Require a fast-forward and verify that the PR
head equals the published SHA. A failure or ambiguous result holds every
reply until the remote state is known. If the run created no commits,
require the PR head still equals the proved SHA.

In a watch, verify `Generated-By: watch-pr` on every commit this run created
before pushing. A missing trailer holds publication because adding it would
change a proved SHA.

## Before each reply

Verify the current PR head and request a freshness check from [select-review-threads](../../select-review-threads/SKILL.md) for the target and the saved snapshot. Only an unchanged open target can receive a new reply. A changed conversation belongs in a fresh verdict and judgment. Use the returned current history to detect a previous delivery before applying the changed-conversation rule.

If the latest comment from the authenticated account is already the exact
signed draft body, record its URL as delivered without posting again.
If there is already a different verified signed latest reply, hold the target
unless it is the same legacy reply pinned and judged incomplete in
[completion verification](auto-completion.md). A footer-only comment is an
ordinary part of the pinned history. In either case, require the existing
freshness and publication checks before replying.
Use the [signature rules](../../select-review-threads/SKILL.md) and persisted delivery results
to distinguish an existing delivery from a newer conversation.
When the latest signed reply awaits an author decision, leave it outstanding
until the conversation changes or the thread is resolved.

Extract the exact body from the saved Markdown into a scratchpad file
and post it via the inline GraphQL mutation:

~~~bash
gh api graphql -f query='
mutation($tid: ID!, $body: String!) {
  addPullRequestReviewThreadReply(
    input: { pullRequestReviewThreadId: $tid, body: $body }
  ) { comment { url } }
}' -f tid='<thread_id>' -F body=@<exact-body-file>
~~~

Record the returned URL for each delivery before advancing. Read back an
ambiguous mutation before any retry. If the exact body is already there,
record delivery. Retry a transient failure once only when the thread is
still open and its history and PR head are unchanged. If the retry is
unsafe or fails, leave that reply pending. A terminal 4xx is undeliverable.
Report held and undeliverable targets with the reason and draft path.

## Resume or fetch again

To resume the same recorded publication attempt, use its final verdict,
draft and proof only after all freshness and duplicate checks pass.
A fresh invocation always fetches and creates a new verdict. Never post a
pending body from another run as part of the new judgment. Do not attempt
another mutation for an undeliverable target from the same run.
