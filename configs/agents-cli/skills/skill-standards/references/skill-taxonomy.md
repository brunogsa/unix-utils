# Skill taxonomy

Choose the owner by asking who makes the decision, who needs to read the artifact and who acts on it.

## Standards, formats and workflows

- [Instruction] Put reusable policy and priorities in `*-standards` as instruction/why pairs.
  - [Why] Reviewers need the reason to apply a rule when cases differ.

- [Instruction] Give independent writers and readers one public owner for each shared format.
  - [Why] Writers and readers can otherwise disagree about valid fields or variants.

  - [Example] A reviewer reads finding fields. A caller that only forwards the file path needs no format guide.

- [Instruction] Create a `*-format` skill only when no existing public guide or tool defines the shared format independently.
  - [Why] Duplicating an authoritative schema creates two places to update.

- [Instruction] Describe the structure, grammar, fields, variants and examples in plain prose in format skills.
  - [Why] Readers need to recognize a valid artifact without following a workflow.

- [Instruction] Prefer one real example per format. Link it from the skill as `references/example-good-<format>.<ext>` using the artifact's native extension.
  - [Why] A finished example shows how to fill in the template.

  - [Example] `design-docs` uses `example-good-adr.md` and `example-good-schema.jsonc`.

- [Instruction] Verify the artifact fits the current format and a human explicitly endorsed it as a good example. Otherwise omit it. Never invent one.
  - [Why] Approving work for delivery alone says nothing about whether others should copy it.

- [Instruction] Default format skills to `user-invocable: false`.
  - [Why] Workflows load them when handling the artifact.

- [Instruction] Keep decisions, step order and side effects in the workflow that performs them.
  - [Why] Reading a format should never trigger a write or publication.

## Shared and private material

- [Instruction] Create a skill for an independent task that lacks a public entry point.
  - [Why] Callers needing only validation can skip the full review.

- [Instruction] Keep single-workflow tasks and formats private, including tools in `scripts/` and templates in `assets/`.
  - [Why] Private files can change with their workflow.

  - [Example] Trace imports and actual calls from agents, hooks, people or the CLI. Mentions in diagrams and examples do not count.

For a single workflow, use the [placement rules](../SKILL.md#earning-the-move-out-of-skillmd) to decide what stays inline. A reference explains a conditional case. An asset supplies something the workflow uses, such as a template.

## Example

A reviewer needs to know what a marker means. The [marker parser](../../parse-ai-markers/SKILL.md) already publishes that grammar. [Addressing comments](../../address-ai-comments/SKILL.md) owns when to answer questions and apply changes.

A rule about what evidence qualifies belongs in [proof standards](../../proof-standards/SKILL.md). A delivery report defines where the score goes. The delivery workflow collects the evidence and writes the report.
