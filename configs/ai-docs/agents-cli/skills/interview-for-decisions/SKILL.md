---
name: interview-for-decisions
description: "Interview the user about a scoped objective. Write the decisions, their rationale and unresolved questions to the caller's notes and brief."
user-invocable: false
---

# Interview for decisions

For open questions in a written spec or plan, use [document questions](references/document-questions.md) and return the decisions for its editor. For an exploratory interview, use the brief workflow below.

Accept the caller's objective, initial context, notes path, and brief path.
Return the brief path and remaining open questions to the caller after the exploratory interview.

## Build the design tree

Turn the seed into a design tree: each open decision is a node, and a node's children are the decisions that only make sense once it is settled.

Read the codebase, config, and git history the seed touches before drafting it. Anything those answer is settled already and never becomes a node for the user.

## Run rounds on the frontier

The frontier is every open decision whose prerequisites are all settled. Decisions blocked behind an open choice upstream stay off it.

Each round covers only the frontier. When a round settles a node, its children join the frontier for the next round.

Why: a question asked before its prerequisite is settled gets answered against an assumption, and reopens once the prerequisite moves.

## Group independent numbered questions

Before opening the question picker, explain the current implementation's observable behavior, its gap and why the gap matters in plain language in chat. Define unfamiliar technical terms before asking the decision.

Cite the relevant primary sources when professional practice informs the decision.

Number each question. Group open decisions whose prerequisites are settled up to the ask-me tool's limit. Present genuine alternatives with the cost and benefit of each.

Put the recommended option first and explain why its trade-offs fit the objective. Follow AGENTS.md's question-tool rules and keep free-text answers available for options the user wishes to challenge or add.

When expanded Codex terminal questions capture scrolling and these shortcuts are displayed, tell the user once with the first question: `Shift+Right for chat scrollback, Shift+Left to return`. Leave the picker collapsed if the user closes it to read.

Fall back to free-text chat only when a question cannot be shaped into options.

Recompute the frontier after each batch so dependent questions use the answers just given.

## Dispatch subagents for environment-answerable facts

Split facts from decisions before asking. A fact is anything the codebase, config, git history, or a web search can answer.

Dispatch a subagent for it, in the background, rather than asking the user or reading it all into this session.

Questions to the user are reserved for preferences, priorities, and context only they hold.

Why: the human is the bottleneck, and a look-up-able fact spends a round on work an agent does for free.

## Record as you go

Write each settled answer to `notes.md` as its round closes: decisions under `## Decisions` with their why, losing alternatives under `## Rejected` with why they lost.

## Close the interview

End the rounds once the frontier is empty and every remaining question has been explicitly parked.

A node the user cannot settle after one re-ask is parked, not re-asked: record it under `## Open questions` in `notes.md`, drop it and its children from the frontier, and carry it into the brief.

A question carried out of the interview lands downstream as an open question and costs the user a whole extra round.

Then compose the caller's brief once, at the path the caller named. Composing it earlier hands off unfinished results.

The brief carries the verbatim seed, every finding with its `file:line` evidence, and every decision with the alternatives it discarded. Elaborate it past what `notes.md` allows, since its reader has zero context.
