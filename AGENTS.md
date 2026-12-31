# AGENTS.md

The root `CLAUDE.md` symlink gives every client the same repository instructions.

Personal workstation setup for macOS and Linux, including Ubuntu and Xubuntu. Part of a six-repo tooling stack (`unix-utils`, `oh-my-zsh`, `tmux`, `neovim`, `ghostty`, `ai-harness`).

## Setup

Run [`./install.sh`](install.sh) only for workstation setup or refresh. It changes system packages and home directory links and replaces `~/.config/copyq` with a link to `configs/copyq`. Back up local CopyQ data first.

## Repository layout

| What to change | Where to edit |
| --- | --- |
| CopyQ clipboard manager settings and tabs | `configs/copyq/` |
| Espanso text expansions | `configs/espanso/default.yml` |
| Global Git settings, linked to `~/.gitconfig` | `configs/git/.gitconfig` |
| Xubuntu XFCE keyboard shortcuts | `configs/xubuntu/xfce4-keyboard-shortcuts.xml` |
| draw.io scratchpad | `configs/draw.io/scratchpad.xml` |
| Packages and symlinks | `install.sh` |

## Editing configuration

- Edit the tracked sources under `configs/`, never the installed links. `git config --global` and `gh auth setup-git` can replace the `~/.gitconfig` symlink with a regular file.

- Mirror additions and removals of packages, config files and symlink targets in `install.sh`.

- Keep scripts and configuration portable. Prefer OS-independent paths. If a tool requires literal home paths, cover both `/Users/...` and `/home/...`.

- After editing `install.sh`, run `bash -n install.sh` and `shellcheck install.sh`.

## Git workflow

Sole maintainer: commit directly to `master`.
