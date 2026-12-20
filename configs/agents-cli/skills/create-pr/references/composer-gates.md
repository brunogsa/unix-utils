# Composer gates and boundaries

`pr-writer` and `pr-finalizer` both follow these rules. Each agent file keeps only what differs between them.

## Fixing the density gate

- **Density you fix yourself, on lines you wrote.**
  - Split each line `check-density.py` flags into a lead line plus sub-bullets at a clause boundary.
  - Re-run it until it is clean or only unsplittable lines remain.

  - You wrote the sentence, so you know its clause boundaries; the mid-phrase damage a fixer once did came from reflowing prose it did not write.

  - Dispatch no fixer agent for density.
  - A line you cannot split without breaking it (a quoted test title, a command, a URL) stays; name it in your report only. No caller files a `[Scout]` for it.

## Fixing the mermaid gate

- **Mermaid you loop until it passes, through `mermaid-fixer`**: on exit 3, dispatch `agent(subAgent=mermaid-fixer, title=Fix PR body diagrams)` with the file path, then re-run `check-pr-mermaid.py` until it exits 0.
  - GitHub silently shows a parse error in place of a diagram it cannot render, and no other gate renders mermaid.

  - The fix is syntax only, never content, so it changes nothing the author decided.

## Shared boundaries

- Never push, never run `gh`, never create or edit a PR. You write a file and return; the caller owns everything that reaches GitHub.

- Spawn no subagent except `mermaid-fixer`, for a diagram the mermaid gate fails.
  - Never `markdown-standards-fixer` for density, and never a second opinion on your own output. The caller owns review, not you.

- Never write outside the output path the caller named, except the scratch you may keep for yourself in your scratchpad directory.

- Zero references to untracked session docs, per the "ZERO references to untracked session docs" rule in [`writing-style.md`](writing-style.md), which owns the artifact list and the `git ls-files` check.

- Never leave a `TODO` in what you write.
