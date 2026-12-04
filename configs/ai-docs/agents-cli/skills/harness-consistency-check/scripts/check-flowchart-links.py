#!/usr/bin/env python3
import glob
import os
import sys
from pathlib import Path

POINTER = b"](assets/flowchart.md)"
FLOWCHART = os.path.join("assets", "flowchart.md")
SKILL_MD = "SKILL.md"
BAD_INPUT = 2
HARNESS_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"


def usage():
    return (
        "check-flowchart-links.py - Verify every skill flowchart\n"
        "and its SKILL.md pointer reference each other.\n"
        "\n"
        "Usage:\n"
        "  check-flowchart-links.py <skills-dir>\n"
        "\n"
        "stdout: one line per skill whose link is one-directional\n"
        "exit: 0 all bidirectional, 1 broken, 2 bad input\n"
    )


def links_flowchart(skill_md):
    try:
        return POINTER in Path(skill_md).read_bytes()
    except OSError:
        return False


def skill_folders(root, relative):
    sys.path.insert(0, str(HARNESS_SCRIPTS))
    from git_ignored import drop_ignored

    pattern = os.path.join(glob.escape(root), "*", relative)
    candidates = sorted(glob.glob(pattern))
    tracked = [path for path in drop_ignored(candidates) if os.path.isfile(path)]
    return [path[: -len(relative) - 1] for path in tracked]


def unlinked_flowcharts(root):
    for skill in skill_folders(root, FLOWCHART):
        if not links_flowchart(os.path.join(skill, SKILL_MD)):
            yield f"{os.path.basename(skill)}: assets/flowchart.md exists, SKILL.md does not link it"


def dangling_pointers(root):
    for skill in skill_folders(root, SKILL_MD):
        has_flowchart = os.path.isfile(os.path.join(skill, FLOWCHART))
        if links_flowchart(os.path.join(skill, SKILL_MD)) and not has_flowchart:
            yield f"{os.path.basename(skill)}: SKILL.md links assets/flowchart.md, file is missing"


def main(arguments):
    if arguments[:1] in (["--help"], ["-h"]):
        sys.stdout.write(usage())
        return 0
    if len(arguments) != 1:
        sys.stderr.write("ERROR: expected exactly one skills directory\n" + usage())
        return BAD_INPUT
    root = arguments[0]
    if not os.path.isdir(root):
        sys.stderr.write(f"ERROR: not a directory: {root}\n")
        return BAD_INPUT

    broken = [*unlinked_flowcharts(root), *dangling_pointers(root)]
    for line in broken:
        print(line)
    return 1 if broken else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
