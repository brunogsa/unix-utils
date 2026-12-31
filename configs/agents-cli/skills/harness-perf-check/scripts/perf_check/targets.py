"""Which CLAUDE.md, skills dir and agents dir one run audits."""

import os
from dataclasses import dataclass
from pathlib import Path

from perf_check.budgets import STANDARD_NAMES
from perf_check.file_listing import AGENTS_CLI_SCRIPTS, agent_files, skill_dirs


class TargetError(Exception):
    """A missing target that must fail the run before any
    report row prints."""


@dataclass(frozen=True)
class Targets:
    label: str
    home: str
    claude_md: str
    skills_dir: str
    agents_dir: str | None
    full_inventory: bool
    codex_roles: frozenset[str]

    @property
    def scripts_dir(self):
        return f"{self.home}/.claude/scripts"

    @property
    def contract_script(self):
        return str(AGENTS_CLI_SCRIPTS / "check-agent-contract.py")


def resolve_targets(path_argument, home):
    """The audit targets for `path_argument` ("" for the user
    config), or TargetError naming what is missing."""
    label, claude_md, skills_dir, tried = _repo_or_user(path_argument, home)
    if not os.path.isfile(claude_md) and not os.path.isdir(skills_dir):
        raise TargetError(f"neither {claude_md} nor {skills_dir} found")
    if not os.path.isdir(skills_dir):
        raise TargetError(f"no skills directory found (tried {tried})")
    root = Path(path_argument).resolve() if path_argument else Path(home) / ".claude"
    checkout = root.parts[-2:] == ("configs", "agents-cli")
    agents_dir = root / "agents" if checkout else Path(home) / ".claude" / "agents"
    if checkout:
        _check_agent_sources(agents_dir, "*.md")
    agents_dir = os.path.realpath(agents_dir) if agents_dir.is_dir() else None
    full_inventory = checkout or not path_argument
    codex_roles = _codex_roles(agents_dir) if full_inventory and agents_dir else frozenset()
    targets = Targets(label, home, claude_md, skills_dir, agents_dir, full_inventory, codex_roles)
    if agents_dir and not os.access(targets.contract_script, os.X_OK):
        raise TargetError(f"agent-contract checker missing: {targets.contract_script}")
    return targets


def _check_agent_sources(directory, pattern):
    if directory.is_symlink():
        raise TargetError(f"redirected agents directory: {directory}")
    for path in directory.glob(pattern):
        if path.is_symlink() and path.resolve().parent != directory:
            raise TargetError(f"external agents source: {path}")


def _codex_roles(agents_dir):
    codex = Path(agents_dir).parent / "codex"
    if codex.is_symlink():
        raise TargetError(f"redirected agents source: {codex}")
    directory = codex / "agents"
    _check_agent_sources(directory, "*.toml")
    return frozenset(path.resolve().stem for path in directory.glob("*.toml") if path.is_file())


def require_inventory(targets):
    if not targets.full_inventory:
        return
    if not os.path.isfile(targets.claude_md):
        raise TargetError(f"missing required {targets.claude_md}")
    roles = {Path(file).stem for file in agent_files(targets.agents_dir)}
    if not roles:
        raise TargetError(f"missing or empty agents inventory for {targets.label}")
    missing_roles = {"Explore", "general-purpose"} - roles
    if missing_roles:
        raise TargetError("missing required agents: " + ", ".join(sorted(missing_roles)))
    entries = set(map(Path, skill_dirs(targets.skills_dir)))
    entries.update(Path(targets.skills_dir) / name for name in STANDARD_NAMES)
    missing = sorted(str(entry / "SKILL.md") for entry in entries if not (entry / "SKILL.md").is_file())
    if missing:
        raise TargetError("missing required skill files: " + ", ".join(missing))


def _repo_or_user(path_argument, home):
    """The label, CLAUDE.md, skills dir and the skills dirs
    tried; a repo's skills sit in .claude/skills or skills/."""
    if not path_argument:
        skills_dir = f"{home}/.claude/skills"
        return "user (~/.claude)", f"{home}/.claude/CLAUDE.md", skills_dir, skills_dir
    nested = f"{path_argument}/.claude/skills"
    sibling = f"{path_argument}/skills"
    skills_dir = sibling if not os.path.isdir(nested) and os.path.isdir(sibling) else nested
    return (
        f"repo ({path_argument})",
        f"{path_argument}/CLAUDE.md",
        skills_dir,
        f"{nested}, {sibling}",
    )
