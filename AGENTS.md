# AGENTS.md

unix-utils bootstraps the workstation and version-controls its configuration. It is the base of the personal tooling stack and has no dependency on the companion repos.

The root `CLAUDE.md` symlink gives Claude Code and Codex CLI the same repository guidance.

## Supported platforms and agents

**Support macOS and Linux, including Ubuntu and Xubuntu, with both Claude Code and Codex CLI.**

Use Claude Code as the reference when the clients differ. Give Codex the closest equivalent or name its fallback for vendor-specific features and paths.

Prefer OS-independent paths. If a tool requires literal home paths, cover both `/Users/...` and `/home/...`. Preserve existing portability when changing shared scripts or configuration.

## Setup and repository layout

```bash
./install.sh
```

[`install.sh`](install.sh) is the rerunnable workstation bootstrap and the source for packages, plugins, and symlinks. It detects the OS itself so a fresh machine can run it before installing the companion repos.

- `configs/` holds the symlink sources, including the shared CopyQ and Espanso configurations and the Xubuntu-specific XFCE shortcuts.

- `configs/agents-cli/` holds the installed instructions, skills, hooks, and client configuration. Changes here can affect other repos.

- Edit the [harness diary and backlog](docs/harness/README.md) only when Bruno requests the change or approves it in advance.

## Editing configuration

- Edit the versioned source under `configs/`. Commands such as Claude Code's `/config`, `git config --global`, and `gh auth setup-git` can replace an installed symlink with a regular file.

- Use the [personal-environment skill](configs/agents-cli/skills/personal-environment/SKILL.md) for installed paths, permissions, and symlink handling.

- Mirror additions and removals of packages, plugins, MCP servers, config files, and symlink targets in `install.sh` so fresh and existing installs agree.

- Install each enabled Claude plugin explicitly. Keep intentionally disabled plugins out of the installer because installing them enables them in the shared settings file.

- Leave session changes to `model` and `effortLevel` in `configs/agents-cli/settings.json` unstaged. Commit intended changes to other settings separately.

- Prefer CLI scripts and skills for workflows the shell can support. Use MCP for capabilities that require it.

- Default new first-party scripts to Python (`.py`), including hooks and tests, so they share the repository's test and quality-metrics tooling. Preserve vendor scripts as supplied.

- Read and edit shared skill files in the versioned skills directory so installed symlinks cannot hide a stale copy.

- When creating or reorganizing skills, use the [skill taxonomy](configs/agents-cli/skills/skill-standards/references/skill-taxonomy.md) to decide where each responsibility belongs.

- When editing repository instruction files, use [agents-md-standards](configs/agents-cli/skills/agents-md-standards/SKILL.md). For reviews, use [agents-md-review](configs/agents-cli/skills/agents-md-review/SKILL.md).

## Delivery risk

For [rate-change-risk](configs/agents-cli/skills/rate-change-risk/SKILL.md), rate changes to this repository Low by default and cap the tier at Medium.

Most workstation changes are reversible through Git. Use Medium when a plausible failure leaves lasting harm that a Git revert cannot repair.

Examples include loss of local or untracked data, disclosure of secrets, destructive operations, and weakened safeguards that permit those outcomes.

Standalone tmux, Neovim, and Ghostty configuration changes are always Low. In mixed changes, assess the other changes against the Medium criteria.

An installer deleting existing CopyQ files can lose local data, whereas changing a reversible keybinding is Low.

The risk tier does not waive existing safety or verification requirements.

## Testing

Run affected suites by suite file path through the repository runner. It refuses a directory.

```bash
./run-tests.py <suite-file-path> [<suite-file-path>...]
```

- Find affected suites by searching for the changed script or entrypoint. Pytest discovers suites using the filename patterns in `pytest.ini`.

- Reserve a full `./run-tests.py` run for the end of a batch or changes to shared test infrastructure, subject to the global limits for slow runs.

- Test runs under the same user share an xdist worker budget of 75% of available logical CPUs, rounded down with a minimum of one, to leave headroom for interactive work.

- Only when the user explicitly says they are stepping away, run `UNIX_UTILS_AWAY=1 ./run-tests.py` with the usual arguments. This leaves one logical CPU for the OS, with a minimum of one worker. The headroom check still applies.

- Keep the setting local to each command so it cannot persist after the user returns. Use the default whenever their absence is uncertain.

- Treat exit 1 as a failed run and exit 2 as a headroom refusal. On exit 2, check machine load before retrying.

- After editing an agent definition, refresh generated Codex agents with `configs/agents-cli/scripts/render-codex-agents.py` if the Codex render hook has not updated them.

## Git workflow

Commit directly to the default branch for this sole-maintainer repo.
