---
name: interview-for-decisions
description: "Use before asking the user a question or offering choices. For interviews, write decisions, reasons and unresolved questions to the requested notes and brief."
user-invocable: false
---

# Interview for decisions

For a single clarification, use only [the question rules](#group-independent-numbered-questions). The interview steps apply when the caller requests a series of decisions.

For open questions in a written spec or plan, use [document questions](references/document-questions.md) and return the decisions for its editor. For an exploratory interview, use the brief workflow below.

Accept the caller's objective, initial context, notes path and brief path.

Return the brief path and remaining open questions to the caller after the exploratory interview.

## Build the design tree

Build a design tree from the initial request. Each node represents an open decision. Its children depend on that decision.

Before drafting the tree, check the relevant code, configuration and git history. Omit questions those sources answer.

## Run rounds on the frontier

The frontier contains only open decisions whose prerequisites are all settled.

Each round covers only the frontier. When a round settles a node, its children join the frontier for the next round.

Asking too early forces the user to assume an answer to a prerequisite. If that answer changes, the user has to decide again.

## Group independent numbered questions

Before opening the question picker, explain in chat what the implementation does, what is missing and why it matters. Use plain language and define unfamiliar terms.

Cite the relevant primary sources when professional practice informs the decision.

Number each question. Group independent decisions up to the question tool's limit so the user can answer them in one round.

Dispatch independent work before waiting for answers. Only work that depends on the decisions needs to wait.

Include the decision and each option's benefits and costs in the question itself.

Put your recommendation first and explain how it fits the objective. Allow a free-text alternative.

Use the available question tool. Keep the turn open until the user answers, skips or supersedes each required question. A queued question can disappear when the turn ends.

When expanded Codex terminal questions capture scrolling and show these shortcuts, tell the user once with the first question. Use `Shift+Right for chat scrollback, Shift+Left to return`.

Leave the picker collapsed if the user closes it to read.

Fall back to free-text chat only when a question cannot be shaped into options.

Recompute the frontier after each batch so dependent questions use the answers just given.

## Dispatch subagents for environment-answerable facts

Split facts from decisions before asking. A fact is anything the codebase, config, git history, or a web search can answer.

Dispatch a background subagent to check the facts. Keep the lookup out of the interview and the main session.

Ask the user only about preferences, priorities and context that only they know.

Asking the user to look up a fact costs an interview round an agent could save.

## Record as you go

At the end of each round, write settled answers and their reasons under `## Decisions` in `notes.md`. Record alternatives and why the user rejected them under `## Rejected`.

## Close the interview

End the rounds once the frontier is empty and every remaining question has been explicitly parked.

If the user cannot settle a question after one follow-up, park it under `## Open questions` in `notes.md`.

Remove it and its children from the frontier and carry the question into the brief.

Each question left open costs the user another round later.

Write the brief once at the path the caller named. Writing it earlier would give the caller incomplete results.

Include the verbatim seed, every finding with its `file:line` evidence and every decision with its rejected alternatives.

Expand on `notes.md` so readers can understand the brief without prior context.
