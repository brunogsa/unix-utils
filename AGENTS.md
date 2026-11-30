# AGENTS.md

This file guides any AI coding agent working in this repository. `CLAUDE.md` is a symlink to it, so Claude Code and Codex CLI read the same text.

## Supported agents: Claude Code and Codex CLI

**CRITICAL: This repo MUST support both Claude Code and Codex CLI.** Every harness change - skill, hook, script, agent, config, instruction - must work in both tools, on macOS and Linux.

- Claude Code is the primary tool: where the two tools differ, Claude Code's behavior wins, and Codex gets the nearest equivalent.
- Never make the harness depend on a capability only one vendor provides, such as Claude Code's claude.ai skill sync, unless the other tool degrades to a named fallback.
  - The same holds for a convention or location only one vendor's tooling defines: a path, folder layout or naming such as a `.claude/` location.

- Why: the harness now serves two vendors, so a single-vendor dependency is a silent hole that surfaces only when work moves to the other tool.

- Example: Bad: defaulting parallel-worktrees to `<repo>/.claude/worktrees/`, Claude Code's own worktree location. Good: `<repo>/../<name>`, the user's own vendor-neutral convention (`~/oh-my-zsh/commands/git-worktree-add.sh:19`).

## What This Repo Is

System setup and configuration versioning repo. Part of a five-repo tooling stack (`unix-utils`, `oh-my-zsh`, `tmux`, `neovim`, `ghostty`). Base repo - no cross-repo dependencies.

`configs/` holds dotfiles that `install.sh` symlinks to their expected locations.

`configs/ai-docs/agents-cli/` holds the **global** Claude Code config (CLAUDE.md, skills, settings.json, hooks), symlinked to `~/.claude/`. Changes there affect every Claude Code session.

## Git workflow

- Sole maintainer: commit directly to the default branch (`master`/`main`) - no feature branch or PR needed.
- This overrides the global "branch first" default, which exists for shared repos where others review changes.

## Setup

```bash
./install.sh
```

Idempotent; safe to re-run. Uses inline OS detection (unlike the other stack repos that source `detect-os.sh` from oh-my-zsh) because this is the base repo with no external dependencies.

## Testing

One command covers the whole repo:

```bash
./run-tests.py   # every bash and node:test suite (all four test trees) plus the pytest.ini python suites
```

**Run only the suites a change touches; run the full suite sparingly.**

While working, pass the affected test files by name: `./run-tests.py <path> [<path>...]`.

Find them by grepping the four test trees, plus every `*.test.py`, `test_*.py` and `*_test.py` file `pytest.ini` collects anywhere in the repo, for the changed file's name - a suite that never names the file cannot exercise it.

Run the full suite only in these two cases:

- Once at the end of a batch of commits, before reporting the batch done.
- When a change touches what many suites share: `run-tests.py` itself, `pytest.ini`, or a script or library that more than one suite runs.

Why: a full run executes every suite in the repo on the human's daily-driver machine, while a targeted run already covers everything the change can break.

Once `configs/ai-docs/agents-cli/.generated/` exists, an edit to `configs/ai-docs/agents-cli/agents/*.md` or `configs/ai-docs/agents-cli/codex/agents/*.toml` turns the suite red until `configs/ai-docs/agents-cli/scripts/render-codex-agents.py` re-runs.

Codex re-renders on its own, on every session start and after its own `apply_patch` edits to an agent `.md` or a Codex-only agent `.toml`, through `configs/ai-docs/agents-cli/hooks/render-codex-agents-hook.py`.

A Claude Code edit to either kind of agent file still needs a manual run of the renderer, or the next Codex session, before the suite's staleness test goes green.

`run-tests.py` discovers bash suites by glob, so a new `test-*.sh` under any of the four trees is picked up with no registration step.

It discovers `node:test` suites the same way, by a `*.test.js` glob over those same four trees, so a new node suite needs no registration step either.

Each node suite is its own PASS/FAIL entry named by its path, so a failing one is re-runnable by hand as `node --test <path>`, and a missing `node` binary fails that entry loudly instead of reading as a pass.

Python suites are collected the normal pytest way, via the repo-root `pytest.ini`.

`pytest` runs as one more suite entry, through the same PASS/FAIL/log-replay path as every bash suite.

Before this, its own exit code alone said nothing about the python suites, so a green `./run-tests.py` could hide a red `pytest`.

A missing `pytest` binary fails that entry loudly rather than silently reading as a pass.

It runs every suite even after one fails, prints the failing suites' output, and exits non-zero if any failed.

Never compose an ad-hoc `for t in .../test-*.sh` loop instead - that is exactly how ten hook suites ended up with nothing enumerating them.

For the same reason, never run `pytest` as a separate manual step again - `./run-tests.py` alone is now the honest answer to "is the repo green."

To run one file, name it: `./run-tests.py <path>` takes a `test-*.sh` bash suite, a `*.test.js` node suite, or `.py` files (run together as one pytest entry).

It goes through the same headroom gate, PASS/FAIL report, log replay and exit codes (0, 1, 2) as a full run, so use it instead of calling `pytest <path>`, `node --test` or `bash` by hand whenever you want the gate and the report.

A named path that does not exist, or is none of those three kinds, exits 1 with its name on stderr and runs nothing.

When you do call the `pytest` binary directly (`pytest <path>`), never use `python3 -m pytest`: `install.sh` installs pytest into its own pipx venv, so no system interpreter can import it and the module form fails with "No module named pytest".

Before any suite runs, `run-tests.py` calls `configs/ai-docs/agents-cli/scripts/check-machine-headroom.py` and refuses to start when it isn't GO - a profiled run averages only ~0.47 cores, so this exists to protect a machine that's already busy, not to serialize otherwise-light runs against each other.

A refused or missing gate exits 2, distinct from exit 1 (a red suite) - that's how a caller tells "didn't run" apart from "ran and failed."

`run-tests.py` calls the gate as `--wait 300`, so exit 2 means it already waited up to 5 minutes for room: retry only after checking what is loading the machine, and never reach for an override by default, since the gate exists to leave the human's machine room.

Only when the user deliberately wants a run on a busy machine, relax the thresholds for that one call with `HEADROOM_MIN_FREE_CPU_PCT`, `HEADROOM_MIN_FREE_MEM_MB`, or `HEADROOM_MIN_FREE_DISK_MB`.

Known gap: the gate samples CPU for 1 second, so two runs launched in the same instant can both read GO before either has loaded the machine, and the `--wait` jitter spreads only the retries, not that first read - only a lock closes that, and this repo accepts the gap rather than pay for a lock again.

## Editing

Always edit source in `configs/`, never the symlink targets.

**Symlink-detaching writes**: `/config`, the `update-config` skill, `git config --global ...`, and a re-run of `gh auth setup-git` all write through temp/lock+rename.

This **replaces the symlink with a regular file** and detaches it from the repo - same hazard, four triggers.

Always edit `configs/ai-docs/agents-cli/settings.json` and `configs/git/.gitconfig` directly. If a symlink has been broken, re-run `install.sh` to restore it.

**`/model`, `/effort`, and `/advisor` write to `settings.json` - never commit that**: these three keys get changed session by session on purpose, so their diff is expected noise, not drift.

Leave it dirty: don't flag it, don't ask whether to commit it, don't commit it. Every other `settings.json` key change still earns its own commit.

The committed values are the declared defaults: `model` `sonnet`, `effortLevel` `medium` (no per-model `modelSettings` overrides), `advisorModel` `opus`. Restore them any time with `git checkout -- configs/ai-docs/agents-cli/settings.json`.

The writes are documented at code.claude.com/docs/en/model-config.md and .../advisor.md.

For a session-only model that never touches the file, use the `s` key inside the `/model` picker, or launch with `claude --model <m>` / `claude --advisor <m>`.

**Permission-glob caveat**: in `settings.json` `permissions.allow`, an `Edit`/`Write` path glob with a SINGLE leading slash (`Edit(/tmp/**)`) is read as project-root-relative and silently matches nothing.

A filesystem-absolute path needs a DOUBLE slash: `Edit(//tmp/**)`.

For a symlinked dir (macOS `/tmp` → `/private/tmp`), add both the symlink path and its resolved target - `//tmp/**` and `//private/tmp/**`.

The failure reads as a missing permission, not a typo, so it recurs on every rediscovery.

**`ccburn collect` runs detached beside the statusline pipe, not inline**: inline, its 3.4-8.5s startup stall blew past Claude Code's 300ms statusline debounce.

The debounce **cancels the in-flight script**, leaving the stale line on screen - detached, the render returns in ~0.9s and `collect` still finishes.

`collect` feeds ccburn's burn-rate TUI but has recorded nothing since 2026-08-10 because the statusline payload stopped carrying `rate_limits`.

Revisit dropping it only if `~/.ccburn/collect_last.json` still shows `"has_rate_limits": false` after a release claims a fix.

## Conventions

- **Cross-platform and Codex are MUSTs** -- **Claude Code is the primary tool and MUST work** on both OSes (macOS + Linux).
  - Codex is the second supported tool and MUST work too, on both OSes.
  - OpenCode and Gemini CLI are removed and are no longer ports to keep in step.
  - Cross-platform (MUST): path-based config needs both home-dir forms (`/Users/...` and `/home/...`); prefer OS-agnostic logic. (See the `personal-environment` skill for the symlink/permission gotchas.)
  - Codex (MUST): a change to shared harness config never leaves Codex broken.
    - Where the two tools differ, Claude Code's behavior wins and Codex gets the nearest equivalent.

  - Why: a config that breaks on the other OS or the second tool is a silent hole that surfaces only when work moves there - non-negotiable.

- **Keep `install.sh` in sync** -- `install.sh` is the canonical bootstrap - the source of truth for a fresh-machine setup.
  - When you add/remove an MCP server, npm global, symlink target, config file, OS package, or plugin, mirror the change in `install.sh`.
  - If unsure, ask.

- **Prefer CLI scripts + skills over MCP servers** - use MCP only for capabilities CLI + skills can't provide.
  - Why: CLI is cheaper in context, easier to debug, and composes via pipes.

- **`install.sh` installs plugins; `settings.json` tracks which are enabled** -- `enabledPlugins: true` only activates an *already-installed* plugin, it does not fetch it.
  - `install.sh` still needs an explicit `claude plugin install <name>@<marketplace>` line for every plugin, mirroring `enabledPlugins`.
  - Exception: a plugin that must stay disabled may stay in `enabledPlugins` as `false` with no install line.

    - Why: `claude plugin install` enables a plugin as it installs it, writing through the `settings.json` symlink.

    - So an install line flips the committed `false` back to `true` on every `install.sh` re-run.

  - Non-official marketplaces are version-controlled the same way, under `extraKnownMarketplaces` in `configs/ai-docs/agents-cli/settings.json`.
  - `claude plugin install <name>@<marketplace>` writes *through* the symlink (it does NOT detach it the way `/config` and `update-config` do).

    - The new `enabledPlugins` entry lands in the repo file directly - just commit it.

  - The official `claude-plugins-official` marketplace is built-in; only non-official marketplaces need an `extraKnownMarketplaces` entry.

- **Read skills from source, not the symlink** -- when reading or auditing a skill, use `configs/ai-docs/agents-cli/skills/<name>/SKILL.md`, not `~/.claude/skills/<name>/`.
  - The symlink target can be replaced silently - same caveat as `settings.json`.
  - **Native skills** (`simplify`, `init`, `review`, `security-review`, `code-review`, `verify`) are built into Claude Code; no local file exists.

    - The local GitHub-PR review skill is `pr-review` (renamed from `code-review` to avoid shadowing the native one).

  - **Plugin skills** (`claude-hud:*`, etc.) live in plugin marketplace dirs, not in this repo.
  - If the source path is missing, check whether the skill is native or plugin-provided before assuming the file is gone.
