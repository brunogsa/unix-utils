# Repository examples and evidence

Use these examples to spot mistakes repository instructions could prevent. Before adding a rule, check that the mistake could happen in this repository.

- **CLI or library.** Record the focused test or regeneration command when an edit changes checked-in output. Ruff documents when changes to CLI options or lint rules require regeneration. [Ruff instructions](https://github.com/astral-sh/ruff/blob/main/AGENTS.md)

- **Web app or monorepo.** Keep package rules and commands local. Vercel's AI SDK explains how to build workspaces so bug reproductions import local packages. [AI SDK instructions](https://github.com/vercel/ai/blob/main/AGENTS.md)

- **Infrastructure or dotfiles.** Identify the desired platform, target environment, or source file when choosing the wrong one changes the result.
  - Name the safe local check and distinguish it from operations that alter infrastructure or the workstation.

  - In unix-utils, edit tracked config sources and let the installer deploy symlinks.

The [AGENTS.md project](https://agents.md/) describes the shared format and gives examples of commands, conventions and nested files. Check each supported client’s documentation to learn how it finds instructions.

## Evidence and limits

- Gloaguen et al. found no general gain in task success and an average inference cost increase above 20% in their evaluation. They found repository overviews unhelpful in their tested settings. [Paper](https://arxiv.org/abs/2602.11988)

- Lulla et al. found lower median runtime and fewer output tokens with comparable task completion behavior in a different sample. [Paper](https://arxiv.org/abs/2601.20404)

Use these results to guide tests on real repository tasks. Keep instructions that change an important decision or prevent a verified mistake.

These studies cannot establish a universal length limit or guarantee better performance.
