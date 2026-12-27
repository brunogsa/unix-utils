---
name: interview-for-decisions
description: "Use before asking the user a question or offering choices, even a single clarification or a question about a spec or plan. Update a local interview brief with each message and return its path and open questions."
user-invocable: false
---

# Interview for decisions

Use one [interview brief](../../formats/interview-brief.md) throughout each interview, even for a single clarification. Only the interviewer updates it and its link in the scratchpad, including after handoff.

For a written spec or plan, also follow [document questions](references/document-questions.md) so its editor knows where each decision belongs.

## Start or resume the brief

Before asking anything, create the brief in the [session scratchpad](../scratchpad/SKILL.md) for the calling skill. Use `interview-for-decisions` for a standalone clarification. Follow the scratchpad naming rules so a new interview never overwrites an earlier one.

Link the actual path from `notes.md`. Start with the caller's objective and context, the user's original message and all known questions. Apply the [message rules](#record-as-you-go) from the first message.

After compaction, follow the scratchpad recovery steps. Reconcile any newer visible replies with the latest saved message and continue in the same file.

## Record as you go

Save each user message immediately, before continuing. Include partial answers, unsolicited additions and corrections, even when several messages arrive in one round.

1. Summarize what prompted the message. Include enough of the numbered choices to explain a reply like "2, then 1" after the question closes.

2. Save the message verbatim.

3. Put your interpretation last so the user can spot a misunderstanding in the edit. Continue without a separate confirmation pause. Silence never confirms your reading.

In the same update, record decisions and reasons, including which earlier choice a correction replaces. Keep unanswered parts open. Update the next step when useful.

Record new questions as they arise. Save brief findings from code and web research with their sources as you learn them. Follow the brief format for links, history and note length.

## Choose the next questions

Check relevant code, configuration and git history first. Omit questions those sources answer. For a single clarification, go straight to the [question rules](#group-independent-numbered-questions) once you have checked the facts.

For several decisions, map which answers depend on others. Ask only questions whose prerequisites are settled. An earlier answer can change which follow-ups matter.

## Group independent numbered questions

Before opening the question picker, explain in chat what the implementation does, what is missing and why it matters. Use plain language and define unfamiliar terms.

Cite the relevant primary sources when professional practice informs the decision.

Group independent decisions up to the question tool's limit so the user can answer them in one round. Before asking, save each numbered question and what its options mean in the brief.

Include the decision and each option's benefits and costs in the question itself.

Put your recommendation first and explain how it fits the objective. Allow a free-text alternative.

Use the available question tool. If it queues a question, [wait for every answer](#wait-for-every-answer).

If scrolling moves through the expanded Codex question instead of the chat and these shortcuts appear, explain them once with the first question. Use `Shift+Right for chat scrollback, Shift+Left to return`.

Leave the picker collapsed if the user closes it to read.

Ask in free-text chat only when you cannot offer a set of options.

After each batch, use the latest answers to decide which questions the user can answer next.

## Wait for every answer

Track each question separately, including optional questions and questions sent together. A tool receipt only confirms delivery. Clear a question when the user answers it, explicitly skips it or replaces it.

Continue independent work, send progress updates and queue other independent questions. Wait for the answers before doing work that depends on them.

Before sending a final answer, check every queued question against the replies. After compaction, recover outstanding questions from the conversation and interview brief. An unrelated message leaves them open.

If any question remains and you have no independent work left, use the available wait tool. If it times out, check for replies and wait again. Silence never closes a question.

## Dispatch subagents for environment-answerable facts

Split facts from decisions before asking. A fact is anything the codebase, config, git history, or a web search can answer.

Have a subagent check the facts in the background and return findings with sources for the brief.

Ask the user only about preferences, priorities and context that only they know.

Asking the user to look up a fact costs an interview round an agent could save.

## Close the interview

If the user cannot settle a question after one follow-up, defer it and its dependent questions in the brief. Skip them in later rounds. Respect any caller limit on follow-ups.

Close once every question is settled or explicitly deferred. Return the same brief's absolute path and remaining open questions to the caller. For later corrections or findings about this interview, use that path and preserve the earlier rounds.
