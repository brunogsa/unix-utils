#!/usr/bin/env python3
# run-legacy-cli-cleanup.py - undo the old OpenCode and Gemini
# CLI setup that an earlier install.sh left on this machine.
#
# Usage:
#   run-legacy-cli-cleanup.py [--home DIR] [--npm-cmd CMD]
#
# stdin: none.
# stdout: one line per removal, plus a manual step for each
#   path that is not a symlink.
# exit: 0 cleaned, 1 npm uninstall failed, 2 usage error.
import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

# The ~/.opencode and ~/.gemini folders stay: the CLIs keep
# their own state there.
LINK_PATHS = [
    ".opencode/skills",
    ".gemini/GEMINI.md",
    ".gemini/skills",
]
NPM_PACKAGES = ["@google/gemini-cli", "opencode-ai"]


def remove_link_or_report(path):
    if path.is_symlink():
        path.unlink()
        print(f"removed symlink {path}")
    elif path.exists():
        print(f"manual step: {path} is not a symlink, remove it by hand")


def list_installed_npm_globals(npm_cmd):
    # `npm ls` exits 1 when it reports problems, so read the
    # JSON on stdout and ignore the exit code.
    command = [*shlex.split(npm_cmd), "ls", "-g", "--depth=0", "--json"]
    result = subprocess.run(command, capture_output=True, text=True)
    try:
        return set(json.loads(result.stdout).get("dependencies", {}))
    except json.JSONDecodeError:
        print(f"cannot read npm ls output: {result.stdout!r}",
              file=sys.stderr)
        return None


def uninstall_npm_globals(npm_cmd):
    installed = list_installed_npm_globals(npm_cmd)
    if installed is None:
        return False
    packages = [pkg for pkg in NPM_PACKAGES if pkg in installed]
    if not packages:
        return True
    command = [*shlex.split(npm_cmd), "uninstall", "-g", *packages]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stderr, file=sys.stderr, end="")
        return False
    print(f"uninstalled npm globals {' '.join(packages)}")
    return True


def main():
    parser = argparse.ArgumentParser(
        description="Remove the old OpenCode and Gemini CLI setup.",
    )
    parser.add_argument("--home", type=Path, default=Path.home())
    parser.add_argument("--npm-cmd", default="npm")
    args = parser.parse_args()

    for relative in LINK_PATHS:
        remove_link_or_report(args.home / relative)
    return 0 if uninstall_npm_globals(args.npm_cmd) else 1


if __name__ == "__main__":
    sys.exit(main())
