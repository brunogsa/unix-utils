"""Which CLAUDE.md, skills dir and agents dir one run audits."""

import os
from dataclasses import dataclass


class TargetError(Exception):
    """A missing target that must fail the run before any
    report row prints."""


@dataclass(frozen=True)
class Targets:
    label: str
    home: str
    claude_md: str
    skills_dir: str
    agents_dir: str

    @property
    def scripts_dir(self):
        return f"{self.home}/.claude/scripts"

    @property
    def contract_script(self):
        return f"{self.scripts_dir}/check-agent-contract.py"


def resolve_targets(path_argument, home):
    """The audit targets for `path_argument` ("" for the user
    config), or TargetError naming what is missing."""
    label, claude_md, skills_dir, tried = _repo_or_user(path_argument, home)
    if not os.path.isfile(claude_md) and not os.path.isdir(skills_dir):
        raise TargetError(f"neither {claude_md} nor {skills_dir} found")
    if not os.path.isdir(skills_dir):
        raise TargetError(f"no skills directory found (tried {tried})")
    agents_dir = os.path.realpath(f"{home}/.claude/agents")
    if not os.path.isdir(agents_dir):
        raise TargetError("cannot resolve ~/.claude/agents (readlink -f)")
    targets = Targets(label, home, claude_md, skills_dir, agents_dir)
    if not os.access(targets.contract_script, os.X_OK):
        raise TargetError(f"agent-contract checker missing: {targets.contract_script}")
    return targets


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
