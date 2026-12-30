# Publish the proved commits and exact draft

The main session publishes from saved records. After the checks pass, the confirmed marks or `--auto` authorize the planned push and replies.

## Before the push

Compare the current branch, local HEAD and saved draft fingerprint with the final proof. Check the live PR base and remote head against the saved source.

Check each target's live history before publishing. Hold the entire push if a fix's source, branch or head changed, proof is missing or a gate failed.

If only a reply was planned for a changed target, hold that reply independently.

Apply the [GitHub Markdown submission checks](../../gh-cli-usage/SKILL.md) to each exact authored reply body before presenting the draft for approval. Hold a reply if the check fails again after any edit.

If the run created commits, push the exact verified commit once. Substitute literal values in `git push <HEAD_REMOTE> '<VERIFIED_HEAD>^{commit}:refs/heads/<PR_HEAD_BRANCH>'`.

Use `origin` when it points to the original PR head repository. In a watch, verify the remote matches the watch's head repository and ref, including for a fork.

Require a fast-forward and verify the PR head equals the published SHA. If the push fails or the result is unclear, hold every reply until you know the remote state.

If the run created no commits, verify the PR head still equals the verified SHA.

In a watch, check every commit the run created for `Generated-By: watch-pr` before pushing. If a trailer is missing, hold publication because adding it changes a verified SHA.

## Before each reply

Verify the current PR head. Ask [select-review-threads](../../select-review-threads/SKILL.md) to check the target against the saved snapshot.
Check the returned history for a previous delivery before deciding how to handle a changed conversation.
Only an unchanged open target can receive a new reply. A changed conversation requires a fresh verdict and judgment.

If the authenticated account's latest comment already matches the exact signed draft, save its [delivery receipt](#delivery-receipt) and skip posting it again.

If the thread's latest comment is a verified signed reply that differs from the draft, hold the target unless [completion verification](auto-completion.md) identified that exact older reply as incomplete.

Treat a comment containing only a footer as ordinary thread history. In either case, run the existing freshness and publication checks before replying.

Use the [signature rules](../../select-review-threads/SKILL.md) and saved delivery results to distinguish an existing delivery from a newer conversation.

If the latest signed reply awaits the author's decision, leave it outstanding until the conversation changes or the thread is resolved.

Extract the exact body from the saved Markdown into a scratchpad file. Post it with the following inline GraphQL mutation.

~~~bash
gh api graphql -f query='
mutation($tid: ID!, $body: String!) {
  addPullRequestReviewThreadReply(
    input: { pullRequestReviewThreadId: $tid, body: $body }
  ) { comment { id url } }
}' -f tid='<thread_id>' -F body=@<exact-body-file>
~~~

## Delivery receipt

Save the reply's GraphQL node `id` and `url` before moving to the next reply. Return both to the watch. Use the reply node's `id` for `reply_id` even when the source comment uses `fullDatabaseId`.

If the result is unclear or either field is missing, reread the thread before retrying. Verify the author, target and exact signed body. Save both fields from the matching reply. Hold an ambiguous match or incomplete receipt without reposting.

Retry a transient failure once, only if the thread remains open and its history and PR head are unchanged. If retrying is unsafe or fails, leave the reply pending.

A terminal 4xx means the reply cannot be delivered. Report held and undeliverable targets with the reason and draft path.

## Resume or fetch again

When resuming a publication attempt, use its final verdict, draft and proof only after all freshness and duplicate checks pass.

A new invocation always fetches again and creates a new verdict. Never post a pending reply from another run as part of the new judgment.

Never attempt another mutation for an undeliverable target in the same run.
