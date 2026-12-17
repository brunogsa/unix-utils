# AGENTS.md

unix-utils bootstraps the workstation and version-controls its configuration. It is the base of the personal tooling stack and has no dependency on the companion repos.

The root `CLAUDE.md` symlink gives Claude Code and Codex CLI the same repository guidance.

## Supported platforms and agents

- [Instruction] Keep every script and configuration working on macOS and Linux, including Ubuntu and Xubuntu.
  - [Why] One repo bootstraps both the macOS and the Xubuntu machines, so a macOS-only change breaks the next install on Linux.

- [Instruction] Keep every workflow usable from both Claude Code and Codex CLI, taking Claude Code as the reference when the two differ.
  - [Why] Both clients load the same installed files, so a Claude-only path silently does nothing in Codex.

- [Instruction] For a vendor-specific feature or path, give Codex the closest equivalent or name its fallback.
  - [Why] An unmapped feature leaves Codex making a wrong call or skipping the step without saying so.

- [Instruction] Prefer OS-independent paths, and where a tool needs a literal home path, cover both `/Users/...` and `/home/...`.
  - [Why] A hard-coded macOS home path fails on Linux, where home directories live under `/home`.

## Setup and repository layout

```bash
./install.sh
```

[`install.sh`](install.sh) is the rerunnable workstation bootstrap and the source for packages, plugins, and symlinks. It detects the OS itself so a fresh machine can run it before installing the companion repos.

`configs/` holds the symlink sources, including the shared CopyQ and Espanso configurations and the Xubuntu-specific XFCE shortcuts.

`configs/ai-docs/agents-cli/` holds the installed instructions, skills, hooks, and client configuration. Changes there can affect other repos.

## Editing configuration

- [Instruction] Edit the versioned source under `configs/`, never the installed copy.
  - [Why] `/config`, `git config --global` and `gh auth setup-git` can replace a symlink with a file, so an installed edit escapes git.

- [Instruction] Load the [personal-environment skill](configs/ai-docs/agents-cli/skills/personal-environment/SKILL.md) before touching installed paths, permissions, or symlinks.
  - [Why] It holds the map from versioned source to installed path, which this file would otherwise duplicate.

- [Instruction] Read and edit shared skill files in the versioned skills directory.
  - [Why] An installed symlink can hide a stale copy, so an edit through it may change the wrong file.

- [Instruction] Mirror every added or removed package, plugin, MCP server, config file, and symlink target in `install.sh`.
  - [Why] A fresh machine gets only what `install.sh` sets up, so a change made by hand exists on one machine only.

- [Instruction] Install each enabled Claude plugin explicitly in `install.sh`.
  - [Why] An enabled plugin the installer never installs is missing on a fresh machine.

- [Instruction] Keep intentionally disabled Claude plugins out of `install.sh`.
  - [Why] Installing a plugin enables it in the shared settings file, undoing the decision to disable it.

- [Instruction] Prefer a CLI script or skill for a workflow the shell can support, and use MCP only for a capability that requires it.
  - [Why] A script or skill loads only when used and runs in both clients, while an MCP server's tools cost context every session.

- [Instruction] Load [agents-md-standards](configs/ai-docs/agents-cli/skills/agents-md-standards/SKILL.md) before editing a repository instruction file.
  - [Why] Those files count rules by marker, and the skill holds the format that keeps each rule countable.

- [Instruction] Review a repository instruction file with [agents-md-review](configs/ai-docs/agents-cli/skills/agents-md-review/SKILL.md).
  - [Why] The review applies the same rubric the author used, so findings match the rules the file was written to.

## Committing

- [Instruction] Commit directly to the default branch.
  - [Why] This is a sole-maintainer repo, so a branch and PR add a review step no one else performs.

- [Instruction] Leave session changes to `model` and `effortLevel` in `configs/ai-docs/agents-cli/settings.json` unstaged.
  - [Why] They change from session to session, so committing one pushes that session's choice onto every machine.

- [Instruction] Commit intended changes to other `settings.json` keys in a commit of their own.
  - [Why] A separate commit keeps a real setting change from hiding among session noise.

## Testing

```bash
./run-tests.py <suite-file-path> [<suite-file-path>...]
```

The runner exits 1 for a failed run and 2 for a headroom refusal, and it refuses a directory.

- [Instruction] Run affected suites by suite file path through `./run-tests.py`.
  - [Why] The runner checks machine headroom before starting, which a bare `pytest` call skips.

- [Instruction] Find affected suites by searching for the changed script or entrypoint.
  - [Why] Pytest discovers suites by the filename patterns in `pytest.ini`, not by folder, so the nearest folder can miss a caller.

- [Instruction] Reserve a full `./run-tests.py` run for the end of a batch or a change to shared test infrastructure.
  - [Why] A full run costs minutes and machine capacity that focused suites spare, within the global limits for slow runs.

- [Instruction] On exit 2, check machine load before retrying.
  - [Why] Exit 2 means nothing ran, so an immediate retry on a busy machine fails the same way and adds load.

- [Instruction] After editing an agent definition, run `configs/ai-docs/agents-cli/scripts/render-codex-agents.py` if the Codex render hook has not updated the generated agents.
  - [Why] Codex reads the generated copies, so an unrendered edit leaves Codex running the old agent.
