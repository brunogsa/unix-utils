---
name: personal-cli-discovery
description: "Discover Bruno's personal CLI commands in ~/oh-my-zsh. USE when user says 'use my script/utility/func' for X, when a shell utility is needed, or for unknown command names."
user-invocable: false
---

# Personal CLI Discovery

You can run Bruno's personal CLI commands in `~/oh-my-zsh/commands/` and `~/oh-my-zsh/lib/` from the terminal.

## How to discover commands

1. List available commands: `ls ~/oh-my-zsh/commands/`
2. List library functions: `ls ~/oh-my-zsh/lib/`
3. Learn usage: run `<command> --help` or `<command> -h`
4. If no help flag exists, read the comment header: `head -20 ~/oh-my-zsh/commands/<script>`

Each file in `commands/` defines a shell function named after the file without `.sh`. `.zshrc` sources these files automatically, so the functions are available globally.

## Category hints

The list gives examples. Always run `--help` for current usage.

- **AI tools**: `ai-request`, `ai-changelog`, `aigitcommit`, `aicmd`, `aicopy`, `aiyank`, `aiappend`, `estimate_tokens`

- **Data processing**: `jsonl-distribution-table.js`, `jsonl-merge-and-sort-by-field.js`, `anonymize-txt`, `gen-schema-from-json`, `json-deep-sort.js` (lives at `~/oh-my-zsh/json-deep-sort.js`, outside `commands/` and `lib/`)

- **Diff/comparison**: `diff-sorted-jsons`, `diff-sorted-txt`
- **Clipboard**: `copy` (cross-platform), `aicopy` (bulk file contents), `aiyank` (paths)
- **Git/review**: `vimreview`, `git-worktree-add`, `git-worktree-clean`
- **Mermaid diagrams**: `render-ascii-mermaid`, `compile-mermaid`, `compile-gantt-mermaid`
- **AWS**: `aws-get-dlq-summary`
- **Vim/editor**: `search-replace-vim`
- **Tmux**: `tmux-pane-words-picker`
- **Notifications**: `notify`
- **System**: `detect-os`, `command-exists`, `list-project-paths`

## Key principles

- Run `--help` each time. Saved instructions can go out of date as commands change.
- Check for an existing script here before writing one.
- Read the source for usage details only if `--help` leaves a question unanswered.
- Run Node.js scripts (`.js` files) with `node`. They also accept `--help`.
