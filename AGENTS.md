# AGENTS.md

The root `CLAUDE.md` symlink gives Claude Code and Codex CLI the same repository instructions.

Use [agents-md-standards](configs/agents-cli/skills/agents-md-standards/SKILL.md) to edit repository instructions and [agents-md-review](configs/agents-cli/skills/agents-md-review/SKILL.md) to review them.

## Supported platforms and agents

Support Claude Code and Codex CLI on macOS and Linux, including Ubuntu and Xubuntu. When features or paths differ, follow Claude Code and give Codex the closest equivalent or name its fallback.

Keep shared scripts and configuration portable. Prefer OS-independent paths. If a tool requires literal home paths, cover both `/Users/...` and `/home/...`.

## Setup and repository layout

Run [`./install.sh`](install.sh) to set up or update the workstation. It detects the OS and needs no companion repos. It replaces `~/.config/copyq`, so check for local data before running it.

[`configs/`](configs/) holds the shared CopyQ and Espanso configurations and Xubuntu's XFCE shortcuts.

Paths in this table start at [`configs/agents-cli/`](configs/agents-cli/). Changes here can affect other repos.

| What to change | Where to edit |
| --- | --- |
| Global instructions for both clients | `AGENTS.md` |
| A discoverable skill's rules or workflow | `skills/<name>/SKILL.md` |
| An internal helper that workflows load only through direct links | `internal-skills/<name>/SKILL.md` |
| Resources private to one skill | Its `references/` for optional reading, `assets/` for templates and `scripts/` for tools |
| A format with independent readers or writers | `formats/<name>.md` or `formats/<name>/FORMAT.md` with companion files |
| Shared commands | `scripts/` |
| Libraries for reuse across workflows | Named packages under `lib/`, such as `lib/review/` |
| Agent definitions | `agents/*.md` for shared agents and `codex/agents/*.toml` for Codex only |
| Event handlers | `hooks/` for code. Register hooks in Claude Code's `settings.json` or Codex's `codex/hooks.json` |
| Tests | `hooks/tests/` for hooks, `scripts/tests/` beside the scripts they cover and `tests/` for checks across components |
| Client settings | `settings.json` for Claude Code and `codex/config.toml` for Codex |

Use the [skill taxonomy](configs/agents-cli/skills/skill-standards/references/skill-taxonomy.md) when creating or reorganizing skills or deciding what to share.

Edit the [harness diary and backlog](docs/harness/README.md) only at Bruno's request or with his prior approval.

## Editing configuration

- Read and edit tracked sources under `configs/`, including skills. Installed copies can go stale. Claude Code's `/config`, `git config --global` and `gh auth setup-git` can replace symlinks with regular files.

- Use [personal-environment](configs/agents-cli/skills/personal-environment/SKILL.md) for installed paths, permissions and symlinks.

- The installer links `~/.codex/agents` and `/etc/codex/config.toml` to output under `configs/agents-cli/.generated/`. After editing agent definitions, run `configs/agents-cli/scripts/render-codex-agents.py` if the hook missed the update.

- Mirror additions and removals of packages, plugins, MCP servers, config files and symlink targets in `install.sh`.

- Install each enabled Claude plugin explicitly. Omit disabled plugins because installation enables them in shared settings.

- Leave session changes to `model` and `effortLevel` in `configs/agents-cli/settings.json` unstaged. Commit intended changes to other settings separately.

- Prefer CLI scripts and skills. Use MCP only when the shell lacks a required capability.

- Default to Python for new first-party scripts, hooks and tests. Preserve vendor scripts as supplied.

## Delivery risk

For [rate-change-risk](configs/agents-cli/skills/rate-change-risk/SKILL.md), default to Low and cap this repo at Medium. Keep all safety and verification checks at either tier.

Use Medium for plausible harm a Git revert cannot repair, including loss of local or untracked data, secret disclosure, destructive operations or weakened safeguards that allow them.

Standalone tmux, Neovim and Ghostty configuration changes are always Low. In mixed changes, assess the rest against the Medium criteria.

## Testing

From a trusted unix-utils checkout, run `python3 -I configs/agents-cli/scripts/run-fast-checks.py --install` to install or refresh the local pre-commit hook. It checks staged files for up to four seconds. New violations block the commit.

Before review, run `python3 -I ~/unix-utils/configs/agents-cli/scripts/run-fast-checks.py --review BASE HEAD` with the two commits under review. It reruns every applicable check, including any that timed out or skipped the hook. Incomplete results block review.

Find affected suites by searching for the changed script or entrypoint. Check [pytest.ini](configs/agents-cli/pytest.ini) for filename patterns. Pass the [runner](configs/agents-cli/run-tests.py) either suite files or quoted exact pytest node IDs. It rejects directories.

```bash
./configs/agents-cli/run-tests.py <suite-file-path> [<suite-file-path>...]
./configs/agents-cli/run-tests.py 'path.py::TestClass::test_name[case-id]'
```

- Reserve a full `./configs/agents-cli/run-tests.py` run for batch completion or shared test infrastructure changes. Follow the global limits for slow commands.

- Share the [worker budget](configs/agents-cli/lib/machine/machine_capacity.py) across the user's repositories and sessions. Count nested workers once. With two or fewer available logical CPUs, hold heavy work immediately, even with `--wait`.

- Only when the user explicitly says they are stepping away, run `UNIX_UTILS_AWAY=1 ./configs/agents-cli/run-tests.py` with the usual arguments. Keep it local to each command. Use the default when uncertain.

  For N available logical CPUs above two, the default limit is `min(floor(0.75 × N), N − 2)`. Away mode allows `N − 2` workers. Both modes leave two CPUs free and check headroom. Full suites can overlap when capacity allows.

- Exit 1 means failure. Exit 2 means the headroom check refused the run. Check machine load before retrying.

- Exit 4 means a node selection error. Check the reported `pytest case:` lines against the requested IDs.

## Git workflow

Commit inline changes directly to `master` by default. This includes work planned in Claude Code or Codex's built-in planning mode.

When implementing a custom spec or plan from [to-spec](configs/agents-cli/skills/to-spec/SKILL.md) or [to-plan](configs/agents-cli/skills/to-plan/SKILL.md), use the following PR workflow even if the client also generated a plan.

Check out a feature branch before starting that implementation. Never commit it directly to `master`.

After the required checks, use [create-pr](configs/agents-cli/skills/create-pr/SKILL.md) to open a draft GitHub PR for each reviewable change.

Target `master` for independent changes. For dependent changes, follow [implement](configs/agents-cli/skills/implement/SKILL.md) to stack PRs. Target the parent branch and identify any other dependencies still visible in the diff.

Send Bruno the PR links in review order. Leave merging to Bruno unless he explicitly asks you to merge. Never enable auto-merge.
