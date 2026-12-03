# Draft signed GitHub replies

After provisional fixes, write the publishable bodies to
`pr-comments_replies_<PR>_<run-id>.md` locally. In a watch, use the run
scratchpad so the clone stays clean. Use a section per eligible
reply with finding ID, thread ID, source comment IDs and links, disposition,
and the exact body in a fenced block. Use a fence longer than any fence in
the body so it can be extracted byte-for-byte. Keep the body separate from
its delivery metadata. Record intentional no-reply decisions in run state.

- For an applied fix, link its PR commits by full SHA. Add the answer if
  the same thread asked a question the commit link does not answer.

- For an answer, explain the result in one or two PT-BR sentences with
  evidence the thread reader can open. Use a pinned GitHub code permalink,
  commit URL or source document link.

- For a decline or deferral, give the reason and consequence in PT-BR.
  Add the relevant evidence and the agreed location for a deferred fix.

- When a decision needs the developer, state the question in PT-BR with
  the evidence and recommended option.

Include `Trace: <KIND> - re: <source-comment-url>` for an applied, skipped or
invalid disposition. Use the source the reply addresses and list all covered
source IDs in the section metadata.

Immediately before the signature, add the
[reply status marker](../../select-review-threads/SKILL.md) on its own line.
Mark a substantive answer, verified fix confirmation, or evidence-backed
decline as final. Mark a question that requires the author's decision as
awaiting a decision.

End every skill-posted reply with the exact signature from
[eligibility](../../select-review-threads/SKILL.md) for this client and mode. The signature marks
the delivery as an action by the skill, including when the developer
provided the wording. Main posts the final local body after the checks.
