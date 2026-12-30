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
# stdout: one line per link made, plus each backup path
# exit: 0 on success, 1 on a missing source, failed sudo step or
#       a config file codex doctor rejects, 2 on bad arguments

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HARNESS = Path("configs/agents-cli")
RESOURCES = ("formats", "internal-skills")
CODEX_CLIENTS = (".agents", ".codex")

# (path under the home folder, source under the repo root)
USER_LINKS = (
    (Path(".codex/AGENTS.md"), HARNESS / "AGENTS.md"),
    (Path(".codex/agents"), HARNESS / ".generated" / "codex-agents"),
    (Path(".agents/skills"), HARNESS / "skills"),
    *((Path(client) / name, HARNESS / name) for client in CODEX_CLIENTS for name in RESOURCES),
)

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


def clear_managed_link(link: Path) -> None:
    if link.is_symlink():
        link.unlink()
    elif link.exists():
        backup = back_up(link)
        print(f"backed up {link} to {backup}")


def ensure_link(*, link: Path, target: Path) -> None:
    resource = link.name in RESOURCES
    if resource and is_resource_link(link, target):
        return
    if is_linked(link=link, target=target):
        return
    link.parent.mkdir(parents=True, exist_ok=True)
    if not resource:
        clear_managed_link(link)
    link.symlink_to(target)
    print(f"linked {link} -> {target}")


def is_linked(*, link: Path, target: Path) -> bool:
    return link.is_symlink() and link.readlink() == target


def is_resource_link(link: Path, source: Path) -> bool:
    return link.is_symlink() and link.is_dir() and link.samefile(source)


def check_resource_destination(link: Path, source: Path) -> None:
    if is_resource_link(link, source):
        return
    if link.is_symlink() or link.exists():
        raise ValueError(f"unmanaged resource: {link}")


def check_resources(home: Path, repo: Path, clients: tuple[str, ...]) -> None:
    for client in clients:
        parent = home / client
        if (parent.is_symlink() or parent.exists()) and not parent.is_dir():
            raise ValueError(f"expected a client directory: {parent}")
    for name in RESOURCES:
        source = repo / HARNESS / name
        if not source.is_dir():
            raise ValueError(f"missing resource directory: {source}")
        for client in clients:
            check_resource_destination(home / client / name, source)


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
    parser.add_argument("--check-claude-resources", action="store_true",
                        help="Also preflight Claude resource destinations before linking.")
    args = parser.parse_args()

    clients = (*CODEX_CLIENTS, ".claude") if args.check_claude_resources else CODEX_CLIENTS
    try:
        check_resources(args.home, args.repo, clients)
    except (ValueError, OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1

    template = args.repo / CONFIG_TEMPLATE
    if not template.exists():
        print(f"missing link source: {template}", file=sys.stderr)
        return 1
    write_rendered_config(repo=args.repo, home=args.home)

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
