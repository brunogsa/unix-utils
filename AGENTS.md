# AGENTS.md

The root `CLAUDE.md` symlink gives Claude Code and Codex CLI the same repository instructions.

Use [agents-md-standards](configs/agents-cli/skills/agents-md-standards/SKILL.md) to edit repository instructions and [agents-md-review](configs/agents-cli/skills/agents-md-review/SKILL.md) to review them.

## Supported platforms and agents

Support Claude Code and Codex CLI on macOS and Linux, including Ubuntu and Xubuntu. When features or paths differ, follow Claude Code and give Codex the closest equivalent or name its fallback.

Keep shared scripts and configuration portable. Prefer OS-independent paths. If a tool requires literal home paths, cover both `/Users/...` and `/home/...`.

## Setup and repository layout

Run [`./install.sh`](install.sh) only for workstation setup or refresh. It changes system packages and home directory links, replaces `~/.config/copyq` and runs `npm install` for both local tool directories. Back up local CopyQ data first.

### Prepare a fresh clone for tests

On macOS or Linux, use Python 3.11 or later for both the runner and pipx's pytest environment. Both need `tomllib`. Use Node.js 22.x from 22.22.2 onward and npm. From the trusted clone root, verify Python and check readiness without writing files.

```bash
python3 --version
python3 configs/agents-cli/scripts/check-test-readiness.py
```

Install pipx with `brew install pipx` on macOS or `sudo apt install pipx` on Ubuntu. Run `pipx ensurepath` and reopen the shell. Follow [install.sh](install.sh) for missing quality and lint tools such as ShellCheck, shfmt and shellmetrics.

Both Python 3 and pytest's pipx environment need PyYAML and markdown-it-py. If the OS manages Python, activate a virtual environment and omit `--user`.

```bash
python3 -m pip install --user PyYAML 'markdown-it-py>=3,<5'
pipx install --python "$(python3 -c 'import sys; print(sys.executable)')" pytest
pipx inject pytest PyYAML 'markdown-it-py>=3,<5' pytest-xdist
pipx install 'lizard>=1.26.0'
pipx install ruff
pipx install import-linter==2.16
```

Run `pipx list` and verify that the pytest entry reports Python 3.11 or later.

For the quality tools and TypeScript scanner, run the corresponding command for each absent private `node_modules` directory. Never run these commands over existing or shared installs. `npm ci` removes installed packages before restoring the pinned versions.

```bash
npm ci --ignore-scripts --prefix configs/agents-cli/scripts/quality_metrics/node_tools
npm ci --ignore-scripts --prefix configs/agents-cli/tools/doc-format
```

For a trusted disposable worktree, skip the in-place npm commands above. Follow [git-worktrees](configs/agents-cli/skills/git-worktrees/SKILL.md). Immediately after lifecycle `inspect` succeeds, run this command from the worktree's root with its reservation values.

```bash
python3 configs/agents-cli/scripts/check-test-readiness.py --prepare-owned RUN ITEM SLOT
```

The command installs missing tools under `~/.agents-cli-node-tools`. Reruns reuse completed installs for the same worktree and locked inputs. If an interruption leaves a partial install, use a fresh worktree. Rerun the read-only check before [testing](#testing).

### Repository layout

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

Edit the harness backlog in `configs/agents-cli/BACKLOG.md` or the [reading list](configs/agents-cli/READING-LIST.md) only at Bruno's request or with his prior approval.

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
