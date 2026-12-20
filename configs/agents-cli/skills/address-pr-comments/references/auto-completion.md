# Verify automatic thread completion

Call [select-review-threads](../../select-review-threads/SKILL.md) with a fresh
snapshot of the current PR head and the original filters. Use the trusted
subset in a watch. Recheck the PR head and base after fetching. If either
moved, treat the result as stale.

Return the checked head and base SHAs, the snapshot digest, and these lists:

- **Answered and open** with the latest verified signed reply URLs. These
  await a human clicking Resolve conversation.

- **Outstanding** with the thread URLs and reasons. Include eligible threads
  without a final reply, questions awaiting a decision, and failed or held
  replies that still lack an answer.

- **Excluded** with thread URLs and exclusion reasons.

Use `complete` when the snapshot is verified and no in-scope thread is
outstanding, `pending` when work or a human decision remains, and `error`
for a failed or stale read. Resolved threads count as complete even when their
comment bodies were skipped. An empty candidate list can still contain an
outstanding decision.

Apply this check after an empty action pass, after publication including a
reply-only run, and after a held pass. Evaluate progress from fresh thread
history and recorded delivery results, because a reply HTTP response alone
cannot establish that the final comment still answers the thread.

On a standalone run, repeat steps 3 through 9 with a fresh verdict when the
snapshot changed and has actionable threads. Keep the same preflight options.
Stop with the outstanding list when the same head and thread history leave
the same work pending without progress, or when only a human decision or an
undeliverable reply remains. Run optional follow-up once using the last proved
push of the invocation.

In a watch, return the result after one action pass. The watch schedules
another pass within its existing budget, so the comment skill cannot spend
more than one pushing round per poll. For `--check-completion`, return the
same result from the fresh snapshot without a new pass or publication.

In a watch, honor the supplied round and push deadline before applying a
fix that needs publication. Keep those threads outstanding with the budget
reason. Reply-only work can continue within the watch window.

## Replies predating status markers

For each in-scope `legacy_signed_reply`, read the pinned full thread and judge
the latest reply against the feedback it addresses. Count a substantive
answer, confirmed fix, or evidence-backed decline as answered. Keep a reply
seeking a decision outstanding until someone responds or resolves the thread.

Bring an acknowledgement without an answer or pending decision back into
the action batch using its verified full transcript and the original
author scope. Record the legacy judgment and reply URL before treating it
as actionable. If the thread changes, judge the new history before acting.
