# Select marked findings

- With no argument or `marked`, use **marked mode**. Select every finding whose heading the developer tagged `[AI!]` (`### 3. [AI!]🟡 [Recommended][refactor] ...`) across all `verdict_quality-gate_*.md` and `verdict_scouts*.md` files.
  - `[AI!: <message>]` in the same slot selects the finding too, and its message is the human's instruction for the fix (§4).

  - The colon is optional. `[AI! <message>]` works the same.

  - `[AI: <note>]` and `[AI?: <question>]` in that position also select the finding. The AI judge assesses the note or answers the question under the shared mark grammar below.

  - Follow `references/stack-mode.md` for branches, pushes and merges.

  - Never select unmarked findings. If no `[AI!]`, `[AI:]` or `[AI?:]` appears, stop and ask the user to mark one. Never fall back to `all`.

## One verdict file

Require exactly one readable verdict file. Reject positional selections and merge-forward requests.
Stop before editing if the file declares a different branch or spans multiple branches.
Pin the supplied path and work only on the current checkout. Skip stack setup and publication.

- Inspect numbered headings outside code fences using the [mark grammar](../SKILL.md#verdict-selection-and-reopening). Warn about malformed marks. Leave unmarked, dropped and unselected findings untouched.

- With no eligible marks, report that result and stop.

## AI marker provenance

Quality-gate records each marker it writes under `## Triage marker provenance` in the verdict as `- N: <exact bracketed marker>`.
Use that section only to attribute outcomes. Select findings from the heading marks.

- Attribute a mark to quality-gate only if exactly one valid entry matches the heading ID and the marker text matches exactly.
  - A human can replace a generated mark between runs. Exact matching preserves attribution across retries without changing marker syntax.

- Remove the matching entry when the outcome replaces or removes the mark. If the fix or judgment fails, keep the entry so the next run can identify the author.
