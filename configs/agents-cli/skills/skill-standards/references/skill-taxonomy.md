# Skill taxonomy

Choose the owner by asking who makes the decision, who needs to read the artifact and who acts on it.

## Skill roles

Keep skills in a flat list. Classify each by what a caller expects by default.

- Knowledge explains existing facts and capabilities.
- A principle guides judgment across situations.
- Standards state the rules for a particular practice.
- An action applies a procedure to the caller's case, even when it only returns an answer.

- Put reusable policy and priorities in `*-standards` as instruction/why pairs.
  - Reviewers need the reason to apply a rule when cases differ.

## Shared formats

- Give independent writers and readers one public owner for each shared format.
  - Writers and readers can otherwise disagree about valid fields or variants.

  - Example. A reviewer reads finding fields. A caller that only forwards the file path needs no format guide.

- Put formats with independent readers or writers in [formats/](../../../formats/). Use `<name>.md` for a single file or `<name>/FORMAT.md` with companion files.
  - Readers can load the format directly without discovering another skill or depending on a skill's private files.

- Describe the structure, grammar, fields, variants and examples in plain prose.
  - Readers need to recognize a valid artifact without following a workflow.

- Skills and agents may depend on formats. Keep formats independent of both, including their names, paths and commands. Preserve names required as literal artifact data.
  - A writer can change or disappear while its documents remain valid.

  - Example. A format can link to another format, its own template or a shared parser or validator that defines accepted syntax. Register each such script with [harness-consistency-check](../../harness-consistency-check/SKILL.md).

- Prefer one real example per format. Link it from the format as `references/example-good-<format>.<ext>` using the artifact's native extension.
  - A finished example shows how to fill in the template.

  - Example. `design-docs` uses `example-good-adr.md` and `example-good-schema.jsonc`.

- Verify the artifact fits the current format and a human explicitly endorsed it as a good example. Otherwise omit it. Never invent one.
  - Approving work for delivery alone says nothing about whether others should copy it.

- Link directly to the shared document where a caller needs it. Keep the files outside `skills/` and avoid symlinks and hardlinks.
  - All consumers read the same definition without adding a skill to the discovery list.

- Keep decisions, step order and side effects in the workflow that performs them.
  - Reading a format should never trigger a write or publication.

## Shared and private material

- Put a helper that only other workflows load in [internal-skills/](../../../internal-skills/). Link to its `SKILL.md` directly from each caller. Keep the helper's own references and assets in its package.
  - Both clients can follow the link without listing the helper as a command.

- Create a skill for an independent task that lacks a public entry point.
  - Callers needing only validation can skip the full review.

- Keep single-workflow tasks and formats private, including tools in `scripts/` and templates in `assets/`.
  - Private files can change with their workflow.

  - Example. Trace imports and actual calls from agents, hooks, people or the CLI. Mentions in diagrams and examples do not count.

For a single workflow, use the [optional reading rules](../SKILL.md#optional-reading) to decide what stays inline. A reference explains a conditional case. An asset supplies something the workflow uses, such as a template.

## Example

The [marker format](../../../formats/ai-marker.md) defines the syntax. The [parser](../../../internal-skills/parse-ai-markers/SKILL.md) extracts markers. [Addressing comments](../../address-ai-comments/SKILL.md) owns when to answer questions and apply changes.

A rule about what evidence qualifies belongs in [proof standards](../../proof-standards/SKILL.md). The [delivery report format](../../../formats/delivery-report.md) defines where the score goes. The workflow collects evidence and writes the report.
