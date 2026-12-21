# AI markers

| Meaning | Standalone marker | Review finding heading |
|---|---|---|
| Note for consideration | `AI: <note>` | `[AI: <note>]` |
| Question requiring evidence | `AI?: <question>` | `[AI?: <question>]` |
| Instruction to act | `AI!: <instruction>` | `[AI!: <instruction>]` |
| Apply an existing finding as written | `AI!` | `[AI!]` |

## Standalone markers

A marker starts a comment or a line of prose. An optional severity tag and a space may precede it, as in `[Important] AI!: retry once`.

The older `AI!` and `AI?` spellings omit the colon. A message after either spelling needs a separating space.

An empty instruction requires an existing finding that supplies the action. Local file comments always need a message. Empty notes, empty questions and other punctuation combinations are invalid.

## Finding headings

The bracketed mark follows the finding number and precedes severity and routing tags, as in `### 3. [AI!]🟡 [Recommended][refactor] ...`.

`[AI! <instruction>]` also carries a fix instruction. Bracketed questions require the colon. The first closing bracket ends the mark.

## Triage marker provenance

Generated heading marks have one bullet per finding under `## Triage marker provenance`, outside the findings. Each bullet has the form `- N: <exact bracketed marker>`, where N is the finding number.

Only one provenance entry for that number with an exact match identifies a generated mark. A missing, changed or duplicate entry leaves the heading mark attributed to the developer.
