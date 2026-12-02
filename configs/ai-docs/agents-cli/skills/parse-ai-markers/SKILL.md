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
code and the triage provenance section from candidate marks. An exact single
provenance entry for the same numbered heading and tag identifies AI triage.
Line numbers refer to the supplied text. For pending comments pass an object
containing `original` and `current` bodies. The returned `markers` and `errors`
have one-based lines in the current body. Only standalone human-added lines
outside Markdown code and quotations are eligible. A marker-looking line
copied from the original finding remains ineligible even if it moved.
