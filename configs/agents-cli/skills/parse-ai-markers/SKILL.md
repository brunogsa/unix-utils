---
name: parse-ai-markers
description: "Read human AI notes, questions, and instructions from files, verdicts, or edited review comments. Return exact marker text and syntax errors without modifying the source."
user-invocable: false
---

# Parse AI markers

The [marker parser](scripts/parse_markers.py) reads the JSON request below. For maintenance, see the [finding tags](scripts/finding_tags.py) and [tests](scripts/tests/).

Accept the source type and the text the human wrote. For an edited GitHub comment, also require the original staged body for that exact comment ID.

Return one entry per marker with its kind, exact text, message and source line. Preserve the caller's record of each marker's origin. Generated triage marks still count as AI-authored.

| Syntax | Kind |
|---|---|
| `AI: <note>` | Note for consideration |
| `AI?: <question>` | Question for an evidence-backed answer |
| `AI!: <instruction>` | Request to act |

Accept an optional severity tag at the start and the older `AI!` and `AI?` spellings without a colon.

In verdict headings, `[AI!]` selects the finding as written and `[AI! <instruction>]` carries the instruction.

Reject empty notes, empty questions and mixed punctuation. Accept an empty instruction only if an existing finding specifies the action. Report each malformed marker and its location.

In local files, look for human annotations in comments. In verdicts, look outside quoted history. Use the source format to exclude examples, quoted code and closed findings.

Run `python3 scripts/parse_markers.py` with JSON on stdin. Line numbers refer to the supplied text.

For files, use `source: "file"` and put the identified comments in `text` (for example, `# AI? why`, `// AI! revise`, or an annotation with the comment prefix removed).

For verdicts, use `source: "verdict"` and put the verdict in `text`. Parse tags in numbered finding headings and standalone markers in the body. Exclude quoted history, code and the triage provenance section.

The provenance section records who marked each finding. Count a marker as AI triage only if exactly one entry matches its numbered heading and tag.

For pending comments, pass an object with `original` and `current` bodies. The returned `markers` and `errors` count lines in the current body starting at 1.

Accept only standalone lines the human added outside Markdown code and quotations. Exclude lines copied from the original finding even if they moved and look like markers.
