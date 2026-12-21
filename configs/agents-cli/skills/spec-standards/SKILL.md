---
name: spec-standards
description: "Supply the spec template and acceptance-criterion conventions for drafting or editing a feature specification."
user-invocable: false
instructions-budget: 1
---

# Spec standards

Accept the feature brief and return the template and writing rules. The writer or editor owns the document in the checkout.

Use the [design-docs](../design-docs/SKILL.md) living-document conventions for location, language, naming, appendix structure and lifetime.

Use the [spec template](assets/spec-template.md), [writing rules](references/spec-writing.md) and [user criterion rules](references/spec-acceptance-criteria.md).

Use [testable-acceptance-criteria](../testable-acceptance-criteria/SKILL.md) for the shared format. The command `~/unix-utils/configs/agents-cli/scripts/get-authoring-template.py spec` returns the template path.

- [Instruction] State each acceptance criterion as observable behavior.
  - [Why] An implementer and reviewer can then test the requirement independently.
