---
name: spec-standards
description: "Supply the spec template and acceptance-criterion conventions for drafting or editing a feature specification."
user-invocable: false
instructions-budget: 1
---

# Spec standards

Use the feature brief as input and return the template and writing rules. The writer or editor makes changes to the spec in the checkout.

Follow [design-docs](../design-docs/SKILL.md) for where to keep the spec, which language and filename to use, and how to organize the appendix.

See [doc-standards](../doc-standards/SKILL.md) for page limits.

Use the [spec template](assets/spec-template.md), [writing rules and section limits](references/spec-writing.md) and [user criterion rules](references/spec-acceptance-criteria.md).

Follow [testable-acceptance-criteria](../testable-acceptance-criteria/SKILL.md) for the shared criterion format. Run `~/unix-utils/configs/agents-cli/scripts/get-authoring-template.py spec` to get the template path.

- [Instruction] State each acceptance criterion as observable behavior.
  - [Why] The implementer and reviewer can test the same requirement independently.
