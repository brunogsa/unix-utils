#!/usr/bin/env python3
# run-harness-folder-rename.py - move the harness folder to
# its agent-neutral name and re-link ~/.claude to it.
#
# Usage:
#   run-harness-folder-rename.py [--install-cmd CMD]
#       [--ps-cmd CMD]
#
# stdin: none.
# stdout: progress lines; stderr: why the run stopped.
# exit: 0 renamed and installed, 1 stopped or install failed,
#   2 usage error.
import argparse
import json
import os
import shlex
import subprocess
import sys
from pathlib import Path

REPO_ROOT = next(p.parent for p in Path(__file__).resolve().parents if p.name == "configs")

# Built from parts so this file never matches its own sweep.
OLD_FOLDER = "configs/ai-docs/" + "claude"
NEW_FOLDER = "configs/agents-cli"
OLD_INSTRUCTIONS = f"{OLD_FOLDER}/CLAUDE.md"
NEW_INSTRUCTIONS = f"{NEW_FOLDER}/AGENTS.md"

# A change to any of these paths is work the move would carry
# along without anyone having reviewed it.
GUARDED_PATHS = [OLD_FOLDER, "install.sh", "run-tests.py", ".gitignore"]

# /model, /effort and /advisor rewrite these three settings.json
# keys on purpose, so a diff in only them is expected noise.
SETTINGS_PATH = f"{OLD_FOLDER}/settings.json"
SESSION_KEYS = ("model", "effortLevel", "advisorModel")


class ProcessListingError(Exception):
    """The process listing failed, so nothing was checked."""


def run_git(*args, check=True):
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True,
        text=True, check=check,
    )


def without_session_keys(settings_text):
    settings = json.loads(settings_text)
    for key in SESSION_KEYS:
        settings.pop(key, None)
    return settings


def is_session_only_settings_change(status_line):
    if status_line[:2] != " M" or status_line[3:] != SETTINGS_PATH:
        return False
    committed = run_git("show", f"HEAD:{SETTINGS_PATH}").stdout
    working = (REPO_ROOT / SETTINGS_PATH).read_text(encoding="utf-8")
    try:
        return without_session_keys(committed) == without_session_keys(working)
    except json.JSONDecodeError:
        return False


def find_dirty_paths():
    status = run_git("status", "--porcelain", "--", *GUARDED_PATHS)
    unreviewed = [
        line for line in status.stdout.splitlines()
        if not is_session_only_settings_change(line)
    ]
    return "\n".join(unreviewed)


def read_process_table(ps_cmd):
    """Map pid to (ppid, command) from one process listing."""
    command = [*shlex.split(ps_cmd), "-A", "-o", "pid=,ppid=,command="]
    try:
        listing = subprocess.run(command, capture_output=True, text=True)
    except OSError as error:
        raise ProcessListingError(
            f"Could not run the process listing command "
            f"'{ps_cmd}': {error}"
        ) from error
    if listing.returncode != 0:
        raise ProcessListingError(
            f"The process listing command '{ps_cmd}' exited "
            f"{listing.returncode}: {listing.stderr.strip()}"
        )
    table = {}
    for line in listing.stdout.splitlines():
        fields = line.split(None, 2)
        if len(fields) == 3 and fields[0].isdigit() and fields[1].isdigit():
            table[int(fields[0])] = (int(fields[1]), fields[2])
    return table


def own_process_tree(table):
    """This script's pid and the ancestors the table reaches."""
    tree = {os.getpid()}
    ancestor = os.getppid()
    while ancestor not in tree:
        tree.add(ancestor)
        if ancestor not in table:
            break
        ancestor = table[ancestor][0]
    return tree


CHROME_NATIVE_HOST_FLAG = "--chrome-native-host"


def is_claude_session(command):
    """True for a claude process that is a session."""
    words = command.split()
    return (
        Path(words[0]).name == "claude"
        and CHROME_NATIVE_HOST_FLAG not in words[1:]
    )


def find_foreign_claude_processes(ps_cmd):
    table = read_process_table(ps_cmd)
    tree = own_process_tree(table)
    return [
        f"{pid} {command}" for pid, (_, command) in table.items()
        if pid not in tree and is_claude_session(command)
    ]


def print_clearing_commands(dirty_status):
    guarded = " ".join(GUARDED_PATHS)
    print(
        "Tracked harness files are dirty, so nothing was moved:\n"
        f"{dirty_status}\n"
        "Keep the changes:\n"
        f"  git add -A -- {guarded} && git commit\n"
        "Or discard them:\n"
        f"  git restore -- {guarded}\n"
        "Then run this script again.",
        file=sys.stderr,
    )


def move_harness_folder():
    """Move the folder, then rename its CLAUDE.md to AGENTS.md
    unless AGENTS.md already holds the instructions, as it does
    once CLAUDE.md is only a symlink to it."""
    run_git("mv", OLD_FOLDER, NEW_FOLDER)
    if not (REPO_ROOT / NEW_INSTRUCTIONS).exists():
        run_git("mv", f"{NEW_FOLDER}/CLAUDE.md", NEW_INSTRUCTIONS)


def rewrite_references():
    """Rewrite every tracked file git grep lists for the old
    folder, listing at run time so a new reference is never
    missed. Returns each file's text from before the rewrite."""
    originals = {}
    for relative in find_files_naming_old_folder():
        path = REPO_ROOT / relative
        text = path.read_text(encoding="utf-8")
        originals[path] = text
        text = text.replace(OLD_INSTRUCTIONS, NEW_INSTRUCTIONS)
        text = text.replace(OLD_FOLDER, NEW_FOLDER)
        path.write_text(text, encoding="utf-8")
    return originals


def roll_back(originals):
    """Undo the rewrite, then the move, in reverse order."""
    for path, text in originals.items():
        path.write_text(text, encoding="utf-8")

    # A CLAUDE.md still present is the symlink the move kept,
    # so AGENTS.md was never renamed and stays put.
    if not (REPO_ROOT / NEW_FOLDER / "CLAUDE.md").is_symlink():
        run_git("mv", NEW_INSTRUCTIONS, f"{NEW_FOLDER}/CLAUDE.md")
    run_git("mv", NEW_FOLDER, OLD_FOLDER)


def undo_move_after_install(originals, install_cmd, reason):
    """Undo the move, then re-run the install so ~/.claude links
    to the old folder again."""
    roll_back(originals)
    run_install(install_cmd)
    print(f"{reason}\nThe move was undone.", file=sys.stderr)


def count_hook_commands(node):
    """Count every "command" entry in a hooks value."""
    if isinstance(node, dict):
        own = 1 if "command" in node else 0
        return own + sum(count_hook_commands(v) for v in node.values())
    if isinstance(node, list):
        return sum(count_hook_commands(item) for item in node)
    return 0


def count_harness_inventory(folder):
    """Skills, agents and hook commands in a folder."""
    root = REPO_ROOT / folder
    settings = json.loads((root / "settings.json").read_text(encoding="utf-8"))
    return {
        "skills": len(list(root.glob("skills/*/SKILL.md"))),
        "agents": len(list(root.glob("agents/*.md"))),
        "hook commands": count_hook_commands(settings.get("hooks", {})),
    }


def print_recorded_counts(before):
    for kind, count in before.items():
        print(f"{kind}: before {count}")


def print_counts_beside(before, after):
    for kind, count in before.items():
        print(f"{kind}: before {count}, after {after[kind]}")


def run_install(install_cmd):
    return subprocess.run(
        shlex.split(install_cmd), cwd=REPO_ROOT
    ).returncode


def find_stale_claude_links():
    """~/.claude links that name the old folder or point at
    nothing, which an install that exits 0 can leave."""
    claude_home = Path.home() / ".claude"
    if not claude_home.is_dir():
        return []
    stale = []
    for link in claude_home.iterdir():
        if not link.is_symlink():
            continue
        target = str(link.readlink())
        if "configs/" in target and (
            OLD_FOLDER in target or not link.exists()
        ):
            stale.append(link)
    return stale


def describe_wrong_claude_links():
    """What an install left wrong in ~/.claude, or None."""
    claude_agents_md = Path.home() / ".claude" / "AGENTS.md"
    if claude_agents_md.exists():
        return (
            f"{claude_agents_md} exists; only CLAUDE.md may link "
            "the shared instructions there."
        )
    stale_links = find_stale_claude_links()
    if stale_links:
        stale_list = "\n".join(map(str, stale_links))
        return f"These ~/.claude links name the old folder:\n{stale_list}"
    return None


def find_files_naming_old_folder():
    listed = run_git("grep", "-lI", "-F", OLD_FOLDER, check=False)
    return listed.stdout.splitlines()


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Move the harness folder to its agent-neutral name."
    )
    parser.add_argument(
        "--install-cmd", default="./install.sh",
        help="command that re-links ~/.claude (default ./install.sh)",
    )
    parser.add_argument(
        "--ps-cmd", default="ps",
        help="command that lists processes (default ps)",
    )
    args = parser.parse_args(argv)

    dirty_status = find_dirty_paths()
    if dirty_status:
        print_clearing_commands(dirty_status)
        return 1

    try:
        running = find_foreign_claude_processes(args.ps_cmd)
    except ProcessListingError as error:
        print(f"{error}\nNothing was moved.", file=sys.stderr)
        return 1
    if running:
        print(
            "A claude process is still running, so nothing was moved:\n"
            + "\n".join(running) + "\nClose it, then run this again.",
            file=sys.stderr,
        )
        return 1

    before = count_harness_inventory(OLD_FOLDER)
    print_recorded_counts(before)
    move_harness_folder()
    originals = rewrite_references()
    if run_install(args.install_cmd) != 0:
        roll_back(originals)
        print("Install command failed; the move was undone.",
              file=sys.stderr)
        return 1
    link_problem = describe_wrong_claude_links()
    if link_problem:
        undo_move_after_install(originals, args.install_cmd, link_problem)
        return 1
    leftovers = find_files_naming_old_folder()
    if leftovers:
        print(
            f"The folder was moved and installed, but tracked files "
            f"still name {OLD_FOLDER}:\n" + "\n".join(leftovers),
            file=sys.stderr,
        )
        return 1
    print_counts_beside(before, count_harness_inventory(NEW_FOLDER))
    print(f"Renamed {OLD_FOLDER} to {NEW_FOLDER} and re-linked.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
