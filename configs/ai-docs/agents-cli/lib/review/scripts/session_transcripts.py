"""Locate one Claude session across all project directories."""

import glob
import os
import sys


def require_session(projects_root, sid):
    projects = sorted(entry.path for entry in os.scandir(projects_root) if entry.is_dir())
    for project in projects:
        main = os.path.join(project, f"{sid}.jsonl")
        if os.path.isfile(main):
            children = os.path.join(project, sid, "subagents", "*.jsonl")
            return main, sorted(glob.glob(children))
    print(f"session {sid!r} not found. Searched project directories:", file=sys.stderr)
    for project in projects:
        print(f"  {project}", file=sys.stderr)
    raise SystemExit(1)
