# Cluster and hand off selected fixes

Read each thread's full history in the verdict and the PR diff at the recorded head. Group findings that need action when they share a cause and a fix.

Keep each thread's finding ID, ordered source IDs, URLs, accepted mark and decision. Findings in a cluster can share a patch and focused proof.

Keep each answer-only decision with its thread.

For each accepted fix, state what the marked request requires (the Rule). List every matching location (the Sites) on added or changed lines throughout the PR.

Give exact paths and lines. One instruction can cover several sites even when the review mentions only one. Exclude questions that need only a reply.

If a note or question leads to a fix, preserve the mark and rationale in the verdict. Save the agreed `AI!:` instruction and its original source in the run state.

Create one parent task per cluster in the tasklist. Add a sub-step for each marked finding.

Include the finding ID, mark, decision, thread ID, source IDs and final commit or reply status. Save the full Rule and Sites in the run state.
Record unmarked findings using the
[shared rules for unselected findings](../../../internal-skills/record-learning/SKILL.md).

## Address-verdicts handoff

Invoke `address-verdicts` in-session. Use the absolute fresh verdict path and exact numbered fix IDs. Skip an empty fix selection.

For a watched fix, recheck its head and selected threads using [thread selection](../SKILL.md#recheck-a-thread) immediately before dispatch.
If the head, resolution, comment order or comment content changed, hold the affected work for a fresh selection and ruling.

~~~text
address-verdicts <absolute review_pr-comments_*.md> #1 #3 --auto
~~~

Pass `pr-comments` context with `mode: apply`, repository and PR, branch, batch base, expected HEAD, verdict path and selected IDs.

Include each mark's origin, thread and source IDs, shared Rules and Sites. For apply and correct, pass only focused proof plans per ID. Keep configured full commands with the caller, outside §2 and worker dispatch.

In each fix commit, list the covered review comment URLs in an `Addresses:` block and changed places in a `Sites:` block. Leave a blank line after `Addresses:` so commitlint parses the footers.

Under `--in-watch`, require `Generated-By: watch-pr` before the final coauthor trailers in every worker commit, including corrections. Use the resulting SHAs for proof and replies.

If preflight protected paths with uncommitted changes, pass them to workers. Hold any fix whose Sites overlap those paths.

Use the [handoff contract](../../address-verdicts/SKILL.md) for apply, correct and finalize. The apply pass returns provisional SHAs and proof.

The main session coordinates the combined review, finalizes outcomes, records them and publishes the results.
