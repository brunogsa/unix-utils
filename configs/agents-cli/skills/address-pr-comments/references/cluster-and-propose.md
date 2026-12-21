# Cluster and hand off selected fixes

Use the verdict's full histories and the PR diff at the recorded head.
Group actionable findings when they share a cause and fix. Each thread
keeps its finding ID, ordered source IDs, URLs, accepted mark and disposition.
A cluster can reuse one patch and focused proof across its finding IDs.
An answer-only decision stays bound to its thread.

For each accepted fix, derive a Rule from the marked request and list
all matching Sites on added or changed lines throughout the PR. A fix
instruction can apply to several sites even when the review points to one.
Use concrete paths and lines. Keep reply-only questions out of the fix
selection. When judging a note or question leads to a fix, preserve the mark
and its rationale in the verdict and add the settled `AI!:` instruction with
the original provenance in the run state.

Create one tasklist parent per cluster and one sub-step per marked
finding, with finding ID, mark, disposition, thread ID, source IDs and final
commit or reply status. Persist the full Rule and Sites in run state.
Record unmarked findings using the
[shared rules for unselected findings](../../record-learning/SKILL.md).

## Address-verdicts handoff

Invoke `address-verdicts` in-session. Use the absolute fresh verdict path and exact numbered fix IDs. Skip an empty fix selection.

For a watched fix, recheck its head and selected threads through [select-review-threads](../../select-review-threads/SKILL.md) immediately before dispatch.
If the head, resolution, comment order or comment content changed, hold the affected work for a fresh selection and ruling.

~~~text
address-verdicts <absolute verdict_pr-comments_*.md> #1 #3 --auto [--test-cmd <cmd>]
~~~

Pass `pr-comments` context with `mode: apply`, repository and PR, branch,
batch base and expected HEAD, verdict path, selected IDs, mark provenance,
per-finding thread and source IDs, and shared Rules and Sites. Pass the
configured test command if known. In each fix commit, list the covered
review comment URLs in an `Addresses:` block and changed places in a
`Sites:` block. Leave a blank line after `Addresses:` for commitlint's
footer parsing. Under `--in-watch`, require
`Generated-By: watch-pr` in every worker commit's trailers before final
coauthor trailers, including a correction. Prove and draft against the SHAs
created with those trailers. When preflight protected dirty paths, pass the
protected paths to workers and hold any fix whose Sites overlap them.

Use the [handoff contract](../../address-verdicts/SKILL.md)
for apply, correct and finalize. The apply pass returns provisional SHAs and
proof. Main owns combined judgment, finalization, outcome records and
publication.
