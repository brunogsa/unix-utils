# Verify automatic thread completion

Call [select-review-threads](../../select-review-threads/SKILL.md) with a fresh snapshot of the current PR head and the original filters. In a watch, use only trusted threads.

Recheck the PR head and base after fetching. If either changed, the result is stale.

Return the checked head and base SHAs, the snapshot digest and the following lists.

- **Answered and open** includes the latest verified signed reply URLs. A human still needs to click Resolve conversation.

- **Outstanding** lists thread URLs and reasons. Include eligible threads without final replies, questions awaiting a decision and failed or held replies that still lack an answer.

- **Excluded** with thread URLs and exclusion reasons.

Use `complete` for a verified snapshot with no outstanding in-scope threads. Use `pending` for remaining work or human decisions and `error` for a failed or stale read.

Resolved threads count as complete even if you skipped their comments. A decision can still be pending when the candidate list is empty.

Check after an empty pass, after publication (even for replies alone) and after a pass where you held work.

Compare fresh thread history with recorded delivery results. An HTTP response alone cannot tell you whether the final comment still answers the thread.

On a standalone run, repeat steps 3 through 9 with a fresh verdict when the snapshot changed and has actionable threads. Keep the same preflight options.

Stop and list outstanding work if the head, history and pending work stay unchanged, or if only a human decision or an undeliverable reply remains.

Run optional follow-up once using the last verified push of this invocation.

In a watch, return after one action pass. The watch schedules further passes within its budget, with at most one pushing round per poll.
For `--check-completion`, return the same result from a fresh snapshot without another pass or publication.

In a watch, check the round limit and push deadline before applying any fix that needs publication.

If either limit prevents a push, leave those threads outstanding and explain which limit applies. You can still send replies within the watch window.

## Replies predating status markers

For each in-scope `legacy_signed_reply`, read the full saved thread and judge the latest reply against the feedback it addresses.

Count a substantive answer, confirmed fix or evidence-backed decline as answered. If the reply asks for a decision, leave it outstanding until someone responds or resolves the thread.

If a reply only acknowledges the comment and leaves no decision pending, return the thread to the batch. Use its verified full transcript and the original author filter.

Record the judgment on the older reply and its URL before including it. If the thread changes, judge the new history before acting.
