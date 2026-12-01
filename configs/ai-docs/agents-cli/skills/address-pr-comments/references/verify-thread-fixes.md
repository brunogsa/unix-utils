
# Fix verification before the push

Why: fixes were posted that did not solve their thread, and the session that wrote a fix reads it as done, so fresh eyes check it before anything is irreversible.

## Collect fresh evidence

1. Capture HEAD and enumerate every target due a reply, including answer-only `AI?`
   clusters, pending replies and automatic judge `none` or `AI?` replies.
   Identify each verification target by its reply destination and the source
   comment or finding it answers. Keep the destination's thread ID or typed
   top-level or summary ID separately for posting. A thread can have an earlier
   pending reply and a distinct new answer, each with its own evidence.
   List each planned reply once with its cluster and source comments. For a
   reply-only run, verify at the fetched PR head.

2. Batch up to five related clusters when they share a review context. Count a
   reply-only target outside any cluster as one cluster for this limit. Give high-risk
   or disputed clusters a reviewer of their own. Dispatch one fresh-context
   `general-purpose` reviewer with `model=opus` per batch.

   Give the reviewer each target ID, its comments and URLs, the rule and sites,
   cluster commits, captured HEAD, and proposed reply. Ask whether the code at
   that SHA meets the request and the reply accurately answers it. Read committed
   content at that SHA so local edits cannot pass as proof. For reply-only
   targets, ask whether the reply answers the request and its claims match that
   SHA. Omit the run's reasoning so the check stays independent.

3. Require a JSON array with one row per target. Each row has `target_id`, `status`
   (`solved` or `not solved`), and nonblank `evidence` citing the relevant
   code or reply claim and its source. Save the target ID array and the result
   array to separate files in the scratchpad. Run
   `python3 <harness>/scripts/check-pr-comment-verification.py
   --targets <target-file> --results <result-file>`.
   Use `verified` rows and inspect `unexpected`. Exit 1 can still return valid rows.
   On exit 2, treat every requested target in that batch as needing a result.

4. Retry each missing or invalid target once as a singleton. Keep valid rows from the
   first batch. If the retry yields no valid row, mark that target held for step 10 and
   leave it unanswered. Save each accepted row with the reviewed SHA, exact
   reply and source comment IDs included in verification. A valid
   `not solved` row goes to the repair pass.

## Repair once, run the gate, and check the final state

1. Make one repair pass over the `not solved` rows. Group shared code gaps by cluster
   and use the step 7 lane for the follow-up commit. Append its SHA to the tasklist
   metadata and run-state. For a reply-only target, repair only its reply.
   If a repair cannot land, keep the gap visible for the final review.

2. Run the opted-in [repo-green gate](opt-in-gates.md) after the repair pass if there
   are commits to gate. On `HALT`, stop before pushing or replying. Compare the
   commits since verification with each target's sites, supporting code, and reply
   claims. If overlap is uncertain, include that target in the final recheck.

3. Pin the SHA returned by the gate. When no gate ran, pin the last
   commit made by this run, or the fetched PR head for reply-only work.
   Recheck affected targets once at that SHA with fresh eyes, using the
   same batching and result coverage rules without a second retry or repair pass.
   Include targets whose code or reply changed in the repair pass.
   Keep untouched evidence pinned to its original SHA
   and record the final SHA used for the impact check. Pin rechecked evidence to the
   post-gate SHA and exact reply text. Any later change to an affected target holds
   that reply for the next run.

4. Hold any target still `not solved` or missing valid evidence for its current
   reply. Leave it open and report why. Persist final outcomes only for verified
   targets, and record the pinned SHA for publishing. If the branch
   changed again, stop before publishing.

Record elapsed verification and repair time, initial reviewer batches and their target
counts, singleton retries, repair commits, final rechecks, and held targets for step 10.
