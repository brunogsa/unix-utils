# Draft signed GitHub replies

After provisional fixes, save the exact replies locally in `pr-comments_replies_<PR>_<run-id>.md`. In a watch, use the run scratchpad to keep the clone clean.

Give each eligible reply its own section with the finding ID, thread ID, source comment IDs and links, decision and exact body in a fenced block.

Use a fence longer than any fence inside the reply so you can extract it byte-for-byte. Keep delivery metadata outside the body. Record deliberate no-reply decisions in the run state.

- For an applied fix, link its PR commits by full SHA. If the link leaves a question in that thread unanswered, answer it too.

- Answer in one or two PT-BR sentences with evidence the reader can open. Link to a pinned GitHub code permalink, commit URL or source document.

- When declining or deferring a fix, explain why and what happens next in PT-BR. Include relevant evidence and the agreed location for a deferred fix.

- If the developer must decide, ask the question in PT-BR and include evidence and a recommendation.

Include `Trace: <KIND> - re: <source-comment-url>` for applied, skipped or invalid outcomes. Cite the source the reply addresses and list all covered source IDs in the section metadata.

Put the [reply status marker](../../select-review-threads/SKILL.md) on its own line immediately before the signature.

Mark a substantive answer, verified fix confirmation or evidence-backed decline as final. Mark a question that requires the author's decision as awaiting a decision.

End every reply the skill posts with the exact signature from [eligibility](../../select-review-threads/SKILL.md) for this client and mode.

The signature identifies the skill as the sender even when the developer supplied the wording. The main session posts the final local text after the checks.
