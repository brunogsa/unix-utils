# Select marked findings

- With no argument or `marked`, use **marked mode**. Select all [marked headings](../../../formats/ai-marker.md#finding-headings) in `review_quality-gate_*.md` and `review_scouts*.md` files.
  - Apply each instruction to its finding (§4). The AI judge assesses notes and answers questions.

  - Follow `references/stack-mode.md` for branches, pushes and merges.

  - Never select unmarked findings. If no heading has a valid mark, stop and ask the user to mark one. Never fall back to `all`.

## One verdict file

Require exactly one readable verdict file. Reject positional selections and merge-forward requests.
Stop before editing if the file declares a different branch or spans multiple branches.
Pin the supplied path and work only on the current checkout. Skip stack setup and publication.

- Inspect numbered headings outside code fences using the [AI marker format](../../../formats/ai-marker.md). Warn about malformed marks. Leave unmarked, dropped and unselected findings untouched.

- With no eligible marks, report that result and stop.

## AI marker provenance

Use [triage marker provenance](../../../formats/ai-marker.md#triage-marker-provenance) only to attribute outcomes. Select findings from the heading marks. A developer may have edited a generated mark between runs.

Remove the matching entry when the outcome replaces or removes the mark. If the fix or judgment fails, keep the entry so the next run can identify the author.
