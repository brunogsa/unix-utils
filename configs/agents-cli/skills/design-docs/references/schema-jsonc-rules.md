# Schema as JSONC - Formatting Rules

Show each request, response or event payload as one annotated JSONC object. Copy `references/example-good-schema.jsonc`. Skip field tables.

For "Schema as jsonc", use real values and tag each field with `type | required|optional | constraints [| description]`.
Include optional fields, show nested objects in full and explain exceptions inline.

Limit each line to 80 characters. Keep short annotations inline.

- The comment formatter reads `.jsonc` files and applies the 64-character source-comment cap. Schemas rendered in Markdown follow the 80-character guidance.

- If the annotation would take the line past 80 characters, wrap it above the field. Put a blank line before the comment so readers can see which field it describes.

- Use "same shape as X" only for a nested object whose schema appears elsewhere. Allow no other shorthand. Never omit a field to save space.
  - Wrap a long `/* ... */` placeholder inside its braces. It represents the value, so keep it inside the object.

- List every enum value inline. For an enum with about 60 values, state its size and give the rule instead.

- For a long value, such as two origin paths in one de/para value, keep the leaf field and move the container path into the comment. Never truncate the value.

- When an enum has several long or multi-word values, list one value per line (`// enum:` header, then `//   - value` per line).
  - This avoids wrapping inline `enum [a, b, c]` mid-value across lines.

- Never wrap a lone trailing word onto a new line.
  - Fit the clause on one line or split it where the idea changes, such as at a semicolon between clauses. Each line should make sense on its own.

- Measure the line with `wc -c` before wrapping it. A line that looks long may already fit within 80 characters.

**The description is optional.** Include it only if it adds information beyond the name and type.

- Omit descriptions that restate the field name, such as `"modular"` → `// indica se é de modelo modular` and `"dataFimVigencia"` → `// data de término da vigência`.

- Explain a constant or enum, give a unit or state a business rule or exception, as in `"tipoEndereco": 1  // fixo 1 = Faturamento conforme doc`.

- Limit each description to one short clause, even if a longer description fits within 80 characters.
  - "Every field needs a description" changes how many fields to describe. The one-clause limit still applies.
  - Delete or shorten an unhelpful description. Never expand it.
