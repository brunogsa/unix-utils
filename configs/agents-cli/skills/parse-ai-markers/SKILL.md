---
name: parse-ai-markers
description: "Read human AI notes, questions, and instructions from files, verdicts, or edited review comments. Return exact marker text and syntax errors without modifying the source."
user-invocable: false
---

# Parse AI markers

Accept the source type and the human-authored text. For an edited GitHub comment,
also require the original staged body associated with that exact comment ID.
Return one entry per marker with kind, verbatim text, message and source line.
Keep provenance supplied by the caller. Generated triage marks remain AI-authored.

| Syntax | Kind |
|---|---|
| `AI: <note>` | Note for consideration |
| `AI?: <question>` | Question for an evidence-backed answer |
| `AI!: <instruction>` | Request to act |

Accept the optional leading severity tag and the legacy colonless `AI!` and
`AI?` spellings. In verdict headings, `[AI!]` selects the finding as written
and `[AI! <instruction>]` carries the instruction. Empty notes and questions
and mixed punctuation are malformed. An empty instruction requires an existing
finding that supplies the action. Report malformed marks with their location.

For local files, inspect human annotations within the file's comment syntax.
For verdicts, inspect marks outside quoted history. Use the source's boundaries
to exclude examples, quoted code and already-closed findings.

Run `python3 scripts/parse_markers.py` with JSON on stdin. File inputs use
`source: "file"` and `text` containing identified comment spans (for example,
`# AI? why`, `// AI! revise`, or an already stripped annotation). Verdict
inputs use `source: "verdict"` and the verdict as `text`. Parse numbered
finding heading tags and standalone body marks. Exclude quoted history,
code and the triage provenance section. A mark counts as AI triage only when
exactly one provenance entry matches its numbered heading and tag.
Line numbers refer to the supplied text.

For pending comments, pass an object with `original` and `current` bodies.
The returned `markers` and `errors` use one-based line numbers in the current body.
Accept only standalone lines the human added outside Markdown code and quotations.
Exclude lines copied from the original finding even if they moved and look like markers.
