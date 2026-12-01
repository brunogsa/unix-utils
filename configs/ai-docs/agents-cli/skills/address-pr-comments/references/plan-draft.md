# Build the address plan from run state

Main projects one entry per cluster, in stored order. Copy the settled action, target IDs, Rule and Sites for an apply action, and any explicit no-reply reason. Fill routine replies from [reply-patterns.md](reply-patterns.md). Carry the concluded answer for each marked `AI?` into its reply.

When any reply still needs original wording, dispatch one read-only general-purpose drafting pass with only those targets, their settled decisions and relevant evidence. Require one reply text per requested target ID. Keep the existing decision and reply destination for every target. If a draft is absent or unusable, fill it in main from the settled decision or hold that reply with its reason.

Persist the plan in the run-state file. It gives apply and reply processing one source for decisions after a compaction.
