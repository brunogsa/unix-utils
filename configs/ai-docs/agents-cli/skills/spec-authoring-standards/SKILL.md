---
name: spec-authoring-standards
description: "Supply the spec template and acceptance-criterion conventions for drafting or editing a feature specification."
user-invocable: false
instructions-budget: 1
---

# Spec authoring standards

Accept the feature brief and return the template and writing rules. The writer or editor owns the document in the checkout.

Use the [design-docs](../design-docs/SKILL.md) living-document conventions for location, language, naming, appendix structure and lifetime.

Use the [spec template](assets/spec-template.md), [writing rules](references/spec-writing.md), and [acceptance-criterion rules](references/spec-acceptance-criteria.md). The public command `~/unix-utils/configs/ai-docs/agents-cli/scripts/get-authoring-template.py spec` returns the template path for callers that need its canonical headings.

- [Instruction] State each acceptance criterion as observable behavior.
  - [Why] An implementer and reviewer can then test the requirement independently.

- [Instruction] Write every criterion entry in the shared shape of the spec template, under a `### UTAC-n` title heading.
  - [Why] One entry shape lets the shape gate and the coverage readers parse a spec and a plan the same way.

- [Instruction] Put each scenario in a collapsed `<details>` block, then a `**Proofs**` tree whose leaves read "(step N of 7)" plus a one-line why.
  - [Why] The collapse keeps the entry scannable, and the leaf wording is what the shape gate checks.

- [Instruction] Take the criterion id and entry patterns from `scripts/plan_tasks/criterion_grammar.py`, never restate them in prose.
  - [Why] The grammar module is the single source, so a copy here would drift from the gate.

- [Instruction] Keep the "How success is verified" section out of the spec, and keep each section limit as the line or comment at its section in the template.
  - [Why] The Proofs trees now carry the verification and the template carries the limits, so a second copy disagrees on the next edit.
