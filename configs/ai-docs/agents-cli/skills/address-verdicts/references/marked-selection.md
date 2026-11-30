# Select marked findings

- Empty, or `marked` - **marked mode**: every finding whose heading the human tagged `[AI!]` (`### 3. [AI!]🟡 [Recommended][refactor] ...`), across every `verdict_quality-gate_*.md` and `verdict_scouts*.md`.
  - `[AI!: <message>]` in the same slot selects the finding too, and its message is the human's instruction for the fix (§4).

  - The colon is optional: `[AI! <message>]` works the same.

  - `[AI: <note>]` and `[AI?: <question>]` in the same slot select the finding too, and the AI judge rules on the note or answers the question, per the shared mark grammar below.

  - Branch, push, and merge-up: `references/stack-mode.md`.

  - An unmarked finding is never selected. With no `[AI!]`, `[AI:]` or `[AI?:]` anywhere, stop and say to mark one - never fall back to `all`.
