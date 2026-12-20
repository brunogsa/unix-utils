---
name: doc-sections-standards
description: "Use when adding, editing or reviewing a glossary, an executive summary or an appendix, or sizing a doc's length, in any .md doc: eval records, research, reports, design docs, specs, plans, flowcharts."
user-invocable: false
instructions-budget: 20
---

# Doc sections standards

Given a doc and the section being written, return the rules for its common sections and its overall shape. For vague words in any section, follow the global AGENTS.md rule "Replace every vague word with the fact behind it".

## Glossary

Given the artifact and its candidate terms, return the selected glossary entries for the caller to insert or compare with an existing glossary.

- [Instruction] Choose and define terms so a reader with no prior project knowledge can understand the document using the glossary.
  - [Why] Unexplained terms force readers to reconstruct relationships before evaluating the design.
  - [Example] Include unfamiliar component names from diagrams and workflows, domain concepts from acceptance criteria, and terms that distinguish possible outcomes.

- [Instruction] Prefer everyday language and explanations at first use before giving a concept its own glossary entry.
  - [Why] A reader should not need to memorize an abstraction that ordinary words can express.

- [Instruction] Select at most eight distinct recurring terms for the main Glossary by their importance to reading diagrams, following workflows, or making decisions.
  - [Why] Eight is a ceiling, and unnecessary definitions slow readers down.

- [Instruction] Put further necessary definitions in an alphabetized `## Extended Glossary` under `# Appendix`.
  - [Example] End the main Glossary with the standalone line "See the [Extended Glossary](#extended-glossary) for additional definitions."
  - [Why] Readers can find secondary terms without expanding the main glossary.

- [Instruction] Display retained terms alphabetically by their visible names, ignoring case, accents, and punctuation at the start or end.
  - [Why] Readers know the name they are looking for and can find it without knowing the order of the workflow.

- [Instruction] Give each retained term one name and definition across both glossaries.
  - [Why] Bundling unrelated terms hides them from readers scanning for one name.

For example, a flowchart can say "Wait for enough memory" in a node and reserve its glossary for workflow-specific terms.

## Executive summary

- [Instruction] Open every doc with an executive summary, with no intro section or paragraph before it.
  - [Why] The reader who needs only the decision reads the summary and stops, and an intro ahead of it delays that answer.

- [Instruction] State the doc's goal and the context a reader with no background needs inside the executive summary.
  - [Why] The summary replaces the intro, so goal and context left out of it reach no reader at all.

- [Instruction] State the doc's decisions and conclusions right after the context they need, by the summary's 2nd paragraph at the latest.
  - [Why] A reader who stops after 1 or 2 paragraphs still leaves with the outcome, unlike when it waits at the summary's end.

  - [Example] Bad: the decision in paragraph 4, or as the first sentence with no context. Good: problem first, answer next, as [Garner](https://www.abajournal.com/columns/article/should-the-bottom-line-be-up-front-only-with-context-says-bryan-garner) argues.

- [Instruction] Write the executive summary as prose using the section limits below.
  - [Why] Bullets drop the links between facts, so a reader with no context cannot rebuild why one finding leads to the next.

- [Instruction] State nothing in the summary that the body does not support.
  - [Why] The summary is often read or forwarded alone, so an unsupported claim spreads with no body to correct it.

- [Instruction] Never point from the summary into the body, as in "see Results"; external links stay allowed.
  - [Why] The summary is often forwarded without its body, so the pointer leads the reader nowhere.

  - [Example] [Northwestern](https://www.nuwrite.northwestern.edu/communities/design/docs/report-writing-in-design/Executive%20Summary_KC.doc): summaries "should never refer the reader to any other part of the report".

- [Instruction] Write the executive summary after the body is written.
  - [Why] A summary drafted first records the outcome you expected, not the one the body found.

  - [Example] [Colorado State](https://writing.colostate.edu/guides/pdfs/guide76.pdf): summaries "should not be written until after your report is finished".

- [Instruction] Re-check the summary against the body whenever the body changes.
  - [Why] The vote-vs-union eval numbers changed twice in one session, and a stale summary misstates the outcome.

- [Instruction] Explain each term the first time the summary uses it.
  - [Why] The Glossary comes after the summary, so an unexplained term stalls the reader who stops at the summary.

  - [Example] Bad: "Union won; vote lost 3 findings". Good: "Keeping any finding one of three audit samples reports caught 3 real findings that majority voting dropped."

- [Instruction] Link every prior study a research or eval record builds on.
  - [Why] A record is read months later by people who missed the session, and an unlinked study sends them hunting.

## Explanatory sections

Keep each of the following sections to at most four short prose paragraphs of at most four sentences each. Use fewer whenever sufficient.

| Spec | Plan |
|---|---|
| Executive Summary | Executive Summary |
| Background and Context | AS-IS |
| Context Diagram | Architecture |
| | Interfaces & Boundaries |
| | General Flow |

Diagrams, tables, code blocks, lists and link definitions do not count toward the prose limit. A diagram alone suffices when it explains the relevant facts. Prose complements the diagram, and supporting details beyond the limit belong in the appendix. Use visible legends for custom markers per `mermaid-diagrams`.

For plans, use [plan-standards](../plan-standards/SKILL.md) for the additional word limits across all rendered formats in AS-IS and the three TO-BE subsections.

Place the Glossary immediately after the Executive Summary in specs and plans.

## Length and appendix

One page is a rendered page (a Google Doc's PDF export) for a paged doc, and 500 words for a Markdown doc.

- [Instruction] **CRITICAL: Keep a doc's core content to 1 page, or at most 6 pages.**
  - [Why] Readers stop before the end, so a long core buries what they came for.

- [Instruction] Keep the whole doc, appendix included, within 16 pages.
  - [Why] A pilot doc hit 17 pages, and past that length even the appendix stops being searched.

- [Instruction] Move every detail the reader only consults, proof included, into an appendix marked optional reading.
  - [Why] A paged doc cannot fold, so the appendix is its only way to keep detail without lengthening the core.

  - [Example] Diagrams not vital to the reading, diagram sources, per-environment detail, code `path:line` pointers, long reference lists, a glossary.

- [Instruction] Place the appendix at the end of the doc, after every core section.
  - [Why] The reader who stops after the core then never meets it, and the AI or auditor who reads on finds it in one place.
