---
name: glossary-standards
description: "Use when adding, editing or reviewing a `## Glossary` section or any list of term definitions in a .md file: docs, eval records, flowcharts, specs, plans, reports. Selects, orders and defines the terms."
user-invocable: false
instructions-budget: 4
---

# Glossary standards

Given the artifact and its candidate terms, return the selected glossary entries for the caller to insert or compare with an existing glossary.

- [Instruction] Keep at most 16 distinct terms in each glossary.
  - [Why] A short list lets readers scan for a definition without losing their place.

- [Instruction] If candidates exceed the cap, retain the highest-ranked terms by importance to reading a diagram, following a workflow, or making a decision.
  - [Why] Losing a term that explains a branch or outcome costs more than explaining a secondary term in context.

- [Instruction] Display retained terms alphabetically by their visible names, ignoring case, accents, and punctuation at the start or end.
  - [Why] Readers know the name they are looking for and can find it without knowing the order of the workflow.

- [Instruction] Give each retained term its own name and definition.
  - [Why] Bundling unrelated terms hides them from readers scanning for one name.

For example, a flowchart can say “Wait for enough memory” in a node and reserve its glossary for workflow-specific terms.
