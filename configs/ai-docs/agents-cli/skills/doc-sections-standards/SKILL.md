---
name: doc-sections-standards
description: "Use when adding, editing or reviewing a glossary, an executive summary or an appendix, or sizing a doc's length, in any .md doc: eval records, research, reports, design docs, specs, plans, flowcharts."
user-invocable: false
instructions-budget: 13
---

# Doc sections standards

Given a doc and the section being written, return the rules for its common sections and its overall shape. For vague words in any section, follow the global AGENTS.md rule "Replace every vague word with the fact behind it".

## Glossary

Given the artifact and its candidate terms, return the selected glossary entries for the caller to insert or compare with an existing glossary.

- [Instruction] Keep at most 16 distinct terms in each glossary.
  - [Why] A short list lets readers scan for a definition without losing their place.

- [Instruction] If candidates exceed the cap, retain the highest-ranked terms by importance to reading a diagram, following a workflow, or making a decision.
  - [Why] Losing a term that explains a branch or outcome costs more than explaining a secondary term in context.

- [Instruction] Display retained terms alphabetically by their visible names, ignoring case, accents, and punctuation at the start or end.
  - [Why] Readers know the name they are looking for and can find it without knowing the order of the workflow.

- [Instruction] Give each retained term its own name and definition.
  - [Why] Bundling unrelated terms hides them from readers scanning for one name.

For example, a flowchart can say "Wait for enough memory" in a node and reserve its glossary for workflow-specific terms.

## Executive summary

- [Instruction] Open every doc with an executive summary, with no intro section or paragraph before it.
  - [Why] The reader who needs only the decision reads the summary and stops, and an intro ahead of it delays that answer.

- [Instruction] State the doc's goal and the context a reader with no background needs inside the executive summary.
  - [Why] The summary replaces the intro, so goal and context left out of it reach no reader at all.

- [Instruction] End the executive summary with the doc's decisions and conclusions.
  - [Why] A reader who stops after the summary still leaves with the outcome the doc exists to record.

- [Instruction] Write the executive summary as prose, 2 to 4 paragraphs of at most 4 sentences each.
  - [Why] Bullets drop the links between facts, so a reader with no context cannot rebuild why one finding leads to the next.

- [Instruction] Make the summary readable by someone with no context, and link every prior study a research or eval record builds on.
  - [Why] A record is read months later by people who missed the session, and an unexplained reference sends them hunting.

  - [Example] Bad: "Union won; vote lost 3 findings". Good: "Keeping any finding one of three audit samples reports caught 3 real findings that majority voting dropped."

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
