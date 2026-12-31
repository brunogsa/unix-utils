---
name: personal-environment
description: "Use for 'use my script', personal or unknown commands, shell utilities, Claude Code or Codex tool equivalents, fallbacks, nested sessions, worktrees, hooks, symlinks, scripts and edits to global AGENTS.md, skills or workstation configs."
user-invocable: false
---

# Personal Environment

## Find a personal command

When Bruno asks for his script, utility or function, a command name is unfamiliar or you need a shell utility, [look up the command](references/personal-commands.md) before writing a new script.

## Client tools

Use the session context to identify which client is running without a shell command. Check the [client guide](references/client-tools.md) for tool names, fallbacks, nested sessions and which commit to use for worktrees.

## Dev stack

Bruno runs tmux in Ghostty, with oh-my-zsh, neovim and Claude Code.

Each of these five repos supports macOS and Linux and has its own `CLAUDE.md`.

- `~/ghostty/` configures the Ghostty terminal.
- `~/tmux/` configures tmux and its neovim and Claude integrations.
- `~/oh-my-zsh/` holds zsh settings, aliases and CLI commands Bruno runs in the terminal. Agents may also call these commands.
- `~/neovim/` configures neovim, including LSP, Treesitter, hotkeys and plugins.
- `~/unix-utils/` handles system setup and tracks CLI helpers, their configuration and global Claude Code settings, including AGENTS.md, skills and hooks.
  - If only agents use a script, package it as a self-contained skill in `~/unix-utils/`. Keep it out of `~/oh-my-zsh/`.

## Configs are symlinked from repos to system locations - always edit the source repo

Two installed files link back to these sources.
- `~/.claude/CLAUDE.md` ← `~/unix-utils/configs/agents-cli/`
- `~/.zshrc` ← `~/oh-my-zsh/.zshrc`

If you edit a copy outside the source repo, Git won’t track the change and the next deployment can overwrite it.

## Symlink + permission-rule gotcha

For a `Bash(...)` rule in `settings.json` under `permissions.allow`, Claude Code matches the **command text as written**. The symlink and its destination count as different commands.

A Bash rule ["doesn't match the same program invoked in a different form"](https://code.claude.com/docs/en/permissions#bash-rule-limits). If you allow only one form, the other still prompts.

- One `~/.claude/...` rule covers both platforms. `check-prose-after-edit.py` prints rerun commands in this form.
- If you use the full path from `realpath`, add one rule per platform because home directories differ.
  - macOS: `"Bash(/Users/brunoagostini/unix-utils/configs/agents-cli/skills/.../script.sh *)"`
  - Linux: `"Bash(/home/brunogsa/unix-utils/configs/agents-cli/skills/.../script.sh *)"`

- Give each interpreter prefix (`bash `, `python3 `) its own rules.

For `Read(...)` and `Edit(...)`, `~/` means the home directory. [Both the requested path and the resolved file](https://code.claude.com/docs/en/permissions#symlinks) must match the allow rule.

Use two leading slashes for absolute paths in Claude Code file permissions, as in `Edit(//tmp/**)`. A single leading slash starts at the project root.

On macOS, also match `//private/tmp/**` when allowing edits through the `/tmp` symlink.

## Platform differences (macOS vs Linux)

Home directories differ by platform. Use `/Users/brunoagostini` on macOS and `/home/brunogsa` on Linux. Where supported, `~` covers both.

Include both entries when a config requires literal paths. A rule for only one platform can fail silently on the other.
