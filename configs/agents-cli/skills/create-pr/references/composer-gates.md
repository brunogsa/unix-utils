# Composer gates and boundaries

`pr-writer` and `pr-finalizer` both follow these rules. Each agent file keeps only what differs between them.

## Fixing the density gate

- **Fix density issues in your own lines.**
  - Split each line `check-density.py` flags where one clause ends and another begins. Keep the main point first and put the remaining details in sub-bullets.
  - Repeat the check until it passes or only lines you cannot safely split remain.

  - You know where each clause ends. A fixer once split a phrase while reformatting someone else's prose.

  - Never delegate density fixes.
  - Preserve lines you cannot safely split, such as quoted test titles, commands and URLs. Name them only in your report. No caller files a `[Scout]` for them.

## Fixing the mermaid gate

- If `check-pr-mermaid.py` exits 3, dispatch `agent(subAgent=mermaid-fixer, title=Fix PR body diagrams)` with the file path. Repeat the check and repair until the check exits 0.
  - If a diagram fails to render, GitHub replaces it with a parse error without warning. No other check renders Mermaid.

  - Fix only syntax. Preserve the author's content and decisions.

## Shared boundaries

- Never push, run `gh`, create a PR or edit one. Return the file to the caller, who handles publication on GitHub.

- Only start `mermaid-fixer`, and only for a diagram that fails the Mermaid check.
  - Never use `markdown-standards-fixer` for density. Never seek a second opinion on your own output. The caller handles review.

- Write only to the output path the caller named. You may also keep temporary files in your scratchpad directory.

- Follow the "ZERO references to untracked session docs" rule in [`writing-style.md`](writing-style.md). It lists the files to avoid and explains the `git ls-files` check.

- Never leave a `TODO` in what you write.
