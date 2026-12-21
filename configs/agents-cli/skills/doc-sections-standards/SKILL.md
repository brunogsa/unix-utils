---
name: doc-sections-standards
description: "Use when adding, editing or reviewing a glossary, an executive summary or an appendix, or sizing a doc's length, in any .md doc: eval records, research, reports, design docs, specs, plans, flowcharts."
user-invocable: false
instructions-budget: 20
---

# Doc sections standards

Return the rules for the requested section and the document as a whole.

Follow the [global instructions](../../AGENTS.md) to replace vague judgments with specific facts and measurements.

## Glossary

Review the document and the suggested terms. Return the glossary entries the caller should add or compare with the existing glossary.

- [Instruction] Choose and define terms so a reader with no prior project knowledge can understand the document using the glossary.
  - [Why] Unexplained terms force readers to work out how concepts fit together before they can assess the design.
  - [Example] Include unfamiliar component names from diagrams and workflows, domain concepts from acceptance criteria, and terms that distinguish possible outcomes.

- [Instruction] Try everyday language or explain a concept at first use before adding a glossary entry.
  - [Why] Readers should not have to learn a new term for something ordinary words can explain.

- [Instruction] Choose up to eight distinct recurring terms for the main Glossary. Prioritize those readers need most to understand diagrams, follow workflows or make decisions.
  - [Why] Readers spend time on every definition, so include fewer than eight when that is enough.

- [Instruction] Put further necessary definitions in an alphabetized `## Extended Glossary` under `# Appendix`.
  - [Example] End the main Glossary with the standalone line "See the [Extended Glossary](#extended-glossary) for additional definitions."
  - [Why] Readers can find secondary terms without expanding the main glossary.

- [Instruction] Sort terms alphabetically as readers see them. Ignore case, accents and punctuation at the start or end.
  - [Why] Readers know the name they are looking for and can find it without knowing the order of the workflow.

- [Instruction] Give each retained term one name and definition across both glossaries.
  - [Why] Readers looking for one term can miss it if it shares an entry with unrelated terms.

For example, a flowchart can say "Wait for enough memory" in a node and reserve its glossary for workflow-specific terms.

## Executive summary

- [Instruction] Open every doc with an executive summary, with no intro section or paragraph before it.
  - [Why] An introduction delays the answer for readers who need only the decision.

- [Instruction] Include the document's goal and enough context for a new reader in the executive summary.
  - [Why] Readers who start with the summary have no separate introduction to supply that context.

- [Instruction] State decisions and conclusions immediately after their context, by the second paragraph of the summary.
  - [Why] Readers who stop after one or two paragraphs still learn the outcome.

  - [Example] Avoid putting the decision in paragraph 4 or before any context. Give the problem first, then the answer, as [Garner](https://www.abajournal.com/columns/article/should-the-bottom-line-be-up-front-only-with-context-says-bryan-garner) argues.

- [Instruction] Write the executive summary as prose using the section limits below.
  - [Why] Bullets can leave new readers guessing how one finding leads to the next.

- [Instruction] Include only claims the body supports in the executive summary.
  - [Why] People often forward the summary alone. Without the body, readers may miss an unsupported claim.

- [Instruction] Never refer to the body in the summary, as in "see Results". External links are allowed.
  - [Why] People often forward the summary alone, leaving readers with a reference they cannot follow.

  - [Example] [Northwestern](https://www.nuwrite.northwestern.edu/communities/design/docs/report-writing-in-design/Executive%20Summary_KC.doc) says summaries "should never refer the reader to any other part of the report".

- [Instruction] Write the executive summary after finishing the body.
  - [Why] If you write the summary first, you may report what you expected to find.

  - [Example] [Colorado State](https://writing.colostate.edu/guides/pdfs/guide76.pdf) says summaries "should not be written until after your report is finished".

- [Instruction] Re-check the summary against the body whenever the body changes.
  - [Why] The vote-vs-union evaluation results changed twice in one session. An old summary can give the wrong outcome.

- [Instruction] Explain each term the first time the summary uses it.
  - [Why] Readers who stop at the summary never reach the Glossary.

  - [Example] Replace "Union won; vote lost 3 findings" with "Keeping any finding one of three audit samples reports caught 3 real findings that majority voting dropped."

- [Instruction] Link to every prior study that a research or evaluation record builds on.
  - [Why] Months later, readers who missed the session may struggle to find an unlinked study.

## Explanatory sections

Limit each section below to four short prose paragraphs of at most four sentences each. Use fewer when they suffice.

| Spec | Plan |
|---|---|
| Executive Summary | Executive Summary |
| Background and Context | AS-IS |
| Context Diagram | Architecture |
| | Interfaces & Boundaries |
| | General Flow |

Diagrams, tables, code blocks, lists and link definitions do not count toward the prose limit.

A diagram can stand alone if it explains the relevant facts. Use prose to supplement it and move details beyond the limit to the appendix.

Follow `mermaid-diagrams` and give custom markers a visible legend.

For plans, [plan-standards](../plan-standards/SKILL.md) sets additional word limits for AS-IS and the three TO-BE subsections. Those limits apply across all rendered formats.

Place the Glossary immediately after the Executive Summary in specs and plans.

## Length and appendix

For paged documents, count rendered pages, as in a Google Doc's PDF export. For Markdown, count 500 words per page.

- [Instruction] **CRITICAL: Keep a doc's core content to 1 page, or at most 6 pages.**
  - [Why] Readers stop before the end, so a long core buries what they came for.

- [Instruction] Keep the whole doc, appendix included, within 16 pages.
  - [Why] One trial document reached 17 pages. Beyond that length readers stop searching even the appendix.

- [Instruction] Move details readers need only for reference, including proof, into an appendix marked as optional reading.
  - [Why] Readers cannot collapse content on a printed page. The appendix keeps details available without extending the core.

  - [Example] Examples include supplementary diagrams, diagram sources, details for each environment, `path:line` references to code, long reference lists and a glossary.

- [Instruction] Place the appendix at the end of the doc, after every core section.
  - [Why] Readers can stop after the core. Auditors and AI agents can find all the supporting details together.
