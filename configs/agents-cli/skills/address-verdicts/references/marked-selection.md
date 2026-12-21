# Select marked findings

- Empty, or `marked` - **marked mode**: every finding whose heading the human tagged `[AI!]` (`### 3. [AI!]🟡 [Recommended][refactor] ...`), across every `verdict_quality-gate_*.md` and `verdict_scouts*.md`.
  - `[AI!: <message>]` in the same slot selects the finding too, and its message is the human's instruction for the fix (§4).

  - The colon is optional. `[AI! <message>]` works the same.

  - `[AI: <note>]` and `[AI?: <question>]` in the same slot select the finding too, and the AI judge rules on the note or answers the question, per the shared mark grammar below.

  - Branch, push, and merge-up: `references/stack-mode.md`.

  - Never select unmarked findings. If no `[AI!]`, `[AI:]` or `[AI?:]` appears, stop and ask the user to mark one. Never fall back to `all`.

## One verdict file

Require exactly one readable verdict file. Reject positional selections and merge-forward requests.
Stop before editing if the file declares a different branch or spans multiple branches.
Pin the supplied path and work only on the current checkout. Skip stack setup and publication.

- Inspect numbered headings outside code fences using the [mark grammar](mark-grammar.md). Warn about malformed marks. Leave unmarked, dropped and unselected findings untouched.

- With no eligible marks, report that result and stop.

## AI marker provenance

Quality-gate records each marker it writes under `## Triage marker provenance` in the verdict as `- N: <exact bracketed marker>`.
Use that section only to attribute outcomes. Select findings from the heading marks.

- Recognize provenance only with one valid entry for the heading ID and an exact marker text match.
  - Why: a human can replace a generated mark between runs. The exact match preserves the author's identity through retries without changing marker syntax.

- Remove the matching provenance entry once the outcome consumes its mark. Retain it across a failed apply or judge so the next run can attribute the mark.
