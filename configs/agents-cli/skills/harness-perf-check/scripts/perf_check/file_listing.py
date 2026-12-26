"""The files each audit measures. Every listing leaves out the
synced/ bucket Anthropic's skill sync owns, any .trash/ folder,
and every path git ignores."""

import glob
import importlib
import os
import sys
from fnmatch import fnmatchcase
from pathlib import Path

AGENTS_CLI_SCRIPTS = Path(__file__).resolve().parents[4] / "scripts"
BUNDLED_PATTERNS = ("*/references/*.md", "*/assets/*.md")


def shared_script(name):
    if str(AGENTS_CLI_SCRIPTS) not in sys.path:
        sys.path.insert(0, str(AGENTS_CLI_SCRIPTS))
    return importlib.import_module(name)


def without_ignored(paths):
    return shared_script("git_ignored").drop_ignored(paths)


def skill_dirs(skills_dir):
    entries = sorted(os.scandir(skills_dir), key=lambda entry: entry.name)
    dirs = [
        entry.path
        for entry in entries
        if entry.is_dir() and entry.name not in ("synced", ".trash")
    ]
    return without_ignored(dirs)


def top_level_skill_files(skills_dir):
    """Each skills/<name>/SKILL.md, hidden dirs left out like a
    shell glob does."""
    paths = sorted(glob.glob(f"{glob.escape(skills_dir)}/*/SKILL.md"))
    paths = [path for path in paths if Path(path).parent.name != "synced"]
    return without_ignored([path for path in paths if os.path.isfile(path)])


def has_top_level_skill(skills_dir):
    return bool(glob.glob(f"{glob.escape(skills_dir)}/*/SKILL.md"))


def bundled_files(skills_dir):
    files = [path for path in _tree_files(skills_dir) if _is_bundled(path)]
    return sorted(without_ignored(files))


def density_skill_files(skills_dir):
    files = [
        path
        for path in _tree_files(skills_dir)
        if os.path.basename(path) == "SKILL.md" or _is_bundled(path)
    ]
    return sorted(without_ignored(files))


def format_files(formats_dir):
    files = [path for path in _tree_files(formats_dir) if path.endswith(".md")]
    return sorted(without_ignored(files))


def agent_files(agents_dir):
    """The regular *.md files directly inside `agents_dir`,
    symlinks left out."""
    if agents_dir is None:
        return []
    entries = os.scandir(agents_dir)
    return sorted(
        entry.path
        for entry in entries
        if entry.is_file(follow_symlinks=False) and fnmatchcase(entry.name, "*.md")
    )


def agent_entry_count(agents_dir):
    if agents_dir is None:
        return 0
    return sum(1 for entry in os.scandir(agents_dir) if fnmatchcase(entry.name, "*.md"))


def _is_bundled(path):
    return any(fnmatchcase(path, pattern) for pattern in BUNDLED_PATTERNS)


def _tree_files(skills_dir):
    """Every file under `skills_dir`, symlinks followed, except
    a symlink back into its own ancestry, which would loop."""
    synced_prefix = f"{skills_dir}/synced/"
    files = []
    for root, dirs, names in os.walk(skills_dir, followlinks=True):
        real_root = os.path.realpath(root)
        dirs[:] = [
            name
            for name in dirs
            if name != ".trash" and not _loops_back(os.path.join(root, name), real_root)
        ]
        files += [os.path.join(root, name) for name in names]
    return [
        path
        for path in files
        if os.path.isfile(path) and not path.startswith(synced_prefix)
    ]


def _loops_back(child, real_parent):
    target = os.path.realpath(child)
    return real_parent == target or real_parent.startswith(target + os.sep)
