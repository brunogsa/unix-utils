# Find a personal command

1. Run `ls ~/oh-my-zsh/commands/` to list available commands.
2. Run `ls ~/oh-my-zsh/lib/` to list library functions.
3. Check the [category hints](#category-hints) for scripts outside those directories. If you still cannot find the requested command, report where you looked and stop the lookup.

4. Run `<command> --help` or `<command> -h` to see how to use the command. For a Node.js script, use `node <script.js> --help`.
5. If the command has no help flag, read its opening comments with `head -20 ~/oh-my-zsh/commands/<script>` or use the script's path in `lib/`.

Each file in `commands/` defines a shell function with the same name minus `.sh`. `.zshrc` loads these files automatically, so you can use the functions from any directory.

## Category hints

These examples can help you recognize a command. Check its help each time because usage can change.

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
