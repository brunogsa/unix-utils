#!/usr/bin/env python3
# run-codex-link-install.py - Link the harness into the Codex
# user-side paths.
#
# Usage:
#   run-codex-link-install.py --home <dir> --repo <dir>
#       [--etc <dir>] [--sudo <cmd>]
#   run-codex-link-install.py --help
#
# stdin: unused
# stdout: one line per link made or removed, and each backup.
#
# exit: 0 on success, 1 on a missing or unreadable source, a
#       failed sudo step or a config codex doctor rejects, 2 on
#       bad arguments

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from skill_caps import read_frontmatter

HARNESS = Path("configs/ai-docs/claude")
SKILLS_SOURCE = HARNESS / "skills"

# Codex reads ~/.agents/skills; this folder holds one link per
# harness skill, so skills/synced never reaches Codex.
CODEX_SKILLS = HARNESS / ".generated" / "codex-skills"
SKILL_FILE = "SKILL.md"
SETTINGS_SOURCE = HARNESS / "settings.json"

# Claude Code never loads a skill its settings.json
# skillOverrides sets to this value.
SKILL_OVERRIDE_OFF = "off"

# (path under the home folder, source under the repo root)
USER_LINKS = (
    (Path(".codex/AGENTS.md"), HARNESS / "CLAUDE.md"),
    (Path(".codex/agents"), HARNESS / ".generated" / "codex-agents"),
    (Path(".agents/skills"), CODEX_SKILLS),
)


class SourceError(Exception):
    """A link source is missing or cannot be read."""


def harness_skill_folders(skills: Path) -> list[Path]:
    """Each skills/ folder holding its own SKILL.md.

    The synced folder holds account buckets, not a SKILL.md,
    so it is left out.
    """
    return sorted(folder for folder in skills.iterdir() if (folder / SKILL_FILE).is_file())


def turned_off_skill_names(settings: Path) -> set[str]:
    """Skill names Claude Code's settings.json turns off."""
    try:
        overrides = json.loads(settings.read_text()).get("skillOverrides", {})
        return {name for name, value in overrides.items() if value == SKILL_OVERRIDE_OFF}
    except (OSError, ValueError, AttributeError) as error:
        raise SourceError(f"cannot read the skill overrides in {settings}: {error}") from error


def skill_name(folder: Path) -> str:
    """The SKILL.md name: line, else the folder name."""
    return read_frontmatter(folder / SKILL_FILE).get("name") or folder.name


def link_codex_skill_folders(*, codex_skills: Path, folders: list[Path]) -> None:
    """Link each folder by name; drop links no folder wants.

    A file someone placed there by hand is never removed.
    """
    codex_skills.mkdir(parents=True, exist_ok=True)
    wanted = {folder.name: folder for folder in folders}
    for entry in sorted(codex_skills.iterdir()):
        if entry.is_symlink() and entry.name not in wanted:
            entry.unlink()
            print(f"removed {entry}")
    for name, folder in wanted.items():
        ensure_link(link=codex_skills / name, target=folder)


def write_codex_skills(*, repo: Path) -> None:
    skills = repo / SKILLS_SOURCE
    if not skills.is_dir():
        raise SourceError(f"missing link source: {skills}")
    turned_off = turned_off_skill_names(repo / SETTINGS_SOURCE)
    folders = [folder for folder in harness_skill_folders(skills)
               if skill_name(folder) not in turned_off]
    link_codex_skill_folders(codex_skills=repo / CODEX_SKILLS, folders=folders)

CONFIG_RENDERED = HARNESS / ".generated" / "codex-config" / "config.toml"

# (path under the system folder, source under the repo root)
SYSTEM_LINKS = (
    (Path("codex/config.toml"), CONFIG_RENDERED),
    (Path("codex/hooks.json"), HARNESS / "codex" / "hooks.json"),
)


CONFIG_TEMPLATE = HARNESS / "codex" / "config.toml"
SERVER_TABLE_PREFIX = "[mcp_servers."
SERVER_VALUE_KEYS = ("command", "args")


def render_config(*, template: str, home: Path) -> str:
    """Expand $HOME in each server table's command and args."""
    rendered = []
    in_server_table = False
    in_args_array = False
    for line in template.splitlines(keepends=True):
        stripped = line.strip()
        if stripped.startswith("["):
            in_server_table = stripped.startswith(SERVER_TABLE_PREFIX)
            in_args_array = False
        elif in_server_table:
            key = stripped.split("=", 1)[0].strip()
            if key in SERVER_VALUE_KEYS:
                in_args_array = key == "args" and "]" not in stripped
                line = line.replace("$HOME", str(home))
            elif in_args_array:
                in_args_array = "]" not in stripped
                line = line.replace("$HOME", str(home))
        rendered.append(line)
    return "".join(rendered)


def write_rendered_config(*, repo: Path, home: Path) -> None:
    rendered = repo / CONFIG_RENDERED
    rendered.parent.mkdir(parents=True, exist_ok=True)
    rendered.write_text(render_config(template=(repo / CONFIG_TEMPLATE).read_text(), home=home))


def back_up(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    backup = path.with_name(f"{path.name}.bak-{stamp}")
    path.rename(backup)
    return backup


def ensure_link(*, link: Path, target: Path) -> None:
    if is_linked(link=link, target=target):
        return
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.is_symlink():
        link.unlink()
    elif link.exists():
        backup = back_up(link)
        print(f"backed up {link} to {backup}")
    link.symlink_to(target)
    print(f"linked {link} -> {target}")


def is_linked(*, link: Path, target: Path) -> bool:
    return link.is_symlink() and link.readlink() == target


def link_system_layer(*, etc: Path, repo: Path, sudo: str) -> None:
    wanted = [(etc / link, repo / source) for link, source in SYSTEM_LINKS]
    if all(is_linked(link=link, target=target) for link, target in wanted):
        return

    # Only a missing or wrong link needs root.
    subprocess.run([sudo, "mkdir", "-p", str(etc / "codex")], check=True)
    for link, target in wanted:
        if link.exists() and not link.is_symlink():
            backup = link.with_name(f"{link.name}.bak-{datetime.now():%Y%m%dT%H%M%S%f}")
            subprocess.run([sudo, "mv", str(link), str(backup)], check=True)
            print(f"backed up {link} to {backup}")
        subprocess.run([sudo, "ln", "-sfn", str(target), str(link)], check=True)
        print(f"linked {link} -> {target}")


# Doctor checks that read the files this install links.
# Auth, network and state checks say nothing about our files.
CONFIG_CHECK_IDS = ("config.load", "mcp.config")

# A check status is "ok", "warning" or "fail": CheckStatus in
# openai/codex rust-v0.172.0, codex-rs/cli/src/doctor.rs
# lines 196-202.
PASSING_STATUSES = ("ok", "warning")


def rejected_config_checks(*, codex: str) -> list[str]:
    """One message per failing or missing doctor config check.

    A doctor run with no usable JSON reply counts as rejected,
    so the install never passes unchecked.
    """
    try:
        reply = subprocess.run([codex, "doctor", "--json"], capture_output=True, text=True)
        checks = json.loads(reply.stdout)["checks"]
        failed = [
            f"codex doctor rejected {check_id}: {checks[check_id]['summary']}"
            if check_id in checks
            else f"codex doctor rejected {check_id}: missing from codex doctor --json"
            for check_id in CONFIG_CHECK_IDS
            if check_id not in checks or checks[check_id]["status"] not in PASSING_STATUSES
        ]
    except (OSError, ValueError, KeyError, TypeError) as error:
        return [f"codex doctor gave no usable reply: {error!r}"]
    return failed


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Link the harness into the Codex user-side paths."
    )
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--etc", type=Path, default=Path("/etc"))
    parser.add_argument("--sudo", default="sudo")
    args = parser.parse_args()

    template = args.repo / CONFIG_TEMPLATE
    if not template.exists():
        print(f"missing link source: {template}", file=sys.stderr)
        return 1
    write_rendered_config(repo=args.repo, home=args.home)
    try:
        write_codex_skills(repo=args.repo)
    except SourceError as error:
        print(error, file=sys.stderr)
        return 1

    links = [(args.home / link, args.repo / source) for link, source in USER_LINKS]
    sources = links + [(None, args.repo / source) for _, source in SYSTEM_LINKS]
    for _, target in sources:
        if not target.exists():
            print(f"missing link source: {target}", file=sys.stderr)
            return 1
    for link, target in links:
        ensure_link(link=link, target=target)
    try:
        link_system_layer(etc=args.etc, repo=args.repo, sudo=args.sudo)
    except subprocess.CalledProcessError as error:
        print(f"system link step failed: {error}", file=sys.stderr)
        return 1
    rejected = rejected_config_checks(codex="codex")
    for name in rejected:
        print(name, file=sys.stderr)
    return 1 if rejected else 0


if __name__ == "__main__":
    sys.exit(main())
