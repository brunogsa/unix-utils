#!/usr/bin/env python3
# run-codex-link-install.py - Link the harness into the Codex
# user-side paths.
#
# Usage:
#   run-codex-link-install.py --home <dir> --repo <dir>
#   run-codex-link-install.py --help
#
# stdin: unused
# stdout: one line per link made, plus each backup path
# exit: 0 on success, 1 on a missing source, 2 on bad arguments

import argparse
import sys
from datetime import datetime
from pathlib import Path

HARNESS = Path("configs/ai-docs/claude")

# (path under the home folder, source under the repo root)
USER_LINKS = (
    (Path(".codex/AGENTS.md"), HARNESS / "CLAUDE.md"),
    (Path(".codex/agents"), HARNESS / ".generated" / "codex-agents"),
    (Path(".agents/skills"), HARNESS / "skills"),
)


def back_up(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S%f")
    backup = path.with_name(f"{path.name}.bak-{stamp}")
    path.rename(backup)
    return backup


def ensure_link(*, link: Path, target: Path) -> None:
    if link.is_symlink() and link.readlink() == target:
        return
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.is_symlink():
        link.unlink()
    elif link.exists():
        backup = back_up(link)
        print(f"backed up {link} to {backup}")
    link.symlink_to(target)
    print(f"linked {link} -> {target}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--repo", type=Path, required=True)
    args = parser.parse_args()

    for relative_link, relative_source in USER_LINKS:
        target = args.repo / relative_source
        if not target.exists():
            print(f"missing link source: {target}", file=sys.stderr)
            return 1
        ensure_link(link=args.home / relative_link, target=target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
