# Composer gates and boundaries

`pr-writer` and `pr-finalizer` both follow these rules. Each agent file keeps only what differs between them.

## Fixing the density gate

- **Fix density issues in your own lines.**
  - Split each line `check-density.py` flags into a lead line plus sub-bullets at a clause boundary.
  - Re-run it until it is clean or only unsplittable lines remain.

  - You know where each clause ends. A fixer once split a phrase while reformatting someone else's prose.

  - Dispatch no fixer agent for density.
  - Preserve lines you cannot safely split, such as quoted test titles, commands and URLs. Name them only in your report. No caller files a `[Scout]` for them.

## Fixing the mermaid gate

- If `check-pr-mermaid.py` exits 3, dispatch `agent(subAgent=mermaid-fixer, title=Fix PR body diagrams)` with the file path. Repeat the check and repair until the check exits 0.
  - GitHub silently shows a parse error in place of a diagram it cannot render, and no other gate renders mermaid.

  - Fix only syntax. Preserve the author's content and decisions.

## Shared boundaries

- Never push, run `gh`, create a PR or edit one. Return the file to the caller, who handles publication on GitHub.

- Spawn no subagent except `mermaid-fixer`, for a diagram the mermaid gate fails.
  - Never `markdown-standards-fixer` for density, and never a second opinion on your own output. The caller owns review, not you.

- Never write outside the output path the caller named, except the scratch you may keep for yourself in your scratchpad directory.

- Zero references to untracked session docs, per the "ZERO references to untracked session docs" rule in [`writing-style.md`](writing-style.md), which owns the artifact list and the `git ls-files` check.

- Never leave a `TODO` in what you write.
