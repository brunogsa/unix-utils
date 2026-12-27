"""The temp tree every new tool runs in: the branch's code with
the base ref's tool configs, so a branch cannot loosen its own
gate.
"""

import fnmatch
import os
import shutil
import tarfile
import tempfile
from contextlib import contextmanager
from pathlib import Path

from quality_metrics.checkout_sources import is_safe_source
from quality_metrics.dependency_trees import extract_tree_at
from quality_metrics.node_tools_install import LOCAL_NODE_MODULES, NODE_TOOLS_BIN
from quality_metrics.tools import ToolError, run_command, run_tool
from reserved_checkout import provisioned_dependency

DEPENDENCY_DIRECTORY = "node_modules"
EXCLUDE_WORKTREES = ":(exclude,top).worktrees"


@contextmanager
def checked_tree(repo_dir, head_ref, base_ref, config_names):
    """A temp tree path, removed on exit.

    With a head ref it holds that ref's files; without one, the
    working tree's tracked and untracked files, no ignored
    one. Every file matching `config_names` (fnmatch patterns
    on the file name) holds its `base_ref` text, and a match
    absent at `base_ref` is deleted. Each outermost
    node_modules of the working tree is linked in.
    """
    repo = Path(repo_dir)
    with tempfile.TemporaryDirectory() as tree_dir:
        tree = Path(tree_dir)
        if head_ref:
            _extract_head(repo, head_ref, tree)
        else:
            _copy_working_files(repo, tree)
        _pin_configs_to_base(repo, tree, base_ref, config_names, working=not head_ref)
        link_dependencies(repo=repo, tree=tree)
        _link_installed_node_tools(repo=repo, tree=tree)
        yield tree


def _extract_head(repo, head_ref, tree):
    try:
        extract_tree_at(repo, head_ref, tree)
    except tarfile.FilterError as refusal:
        raise ToolError(f"{head_ref} holds a link leaving the tree: {refusal}") from refusal


def _copy_working_files(repo, tree):
    listed = run_tool(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", EXCLUDE_WORKTREES],
        cwd=repo,
    ).split("\0")
    for name in filter(None, listed):
        relative = Path(name)
        if DEPENDENCY_DIRECTORY in relative.parts or _has_linked_parent(root=repo, relative=relative):
            continue
        source = repo / relative
        destination = tree / relative
        if source.is_symlink():
            _copy_local_link(repo=repo, tree=tree, relative=relative)
        elif source.is_file():
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination, follow_symlinks=False)


def _copy_local_link(*, repo, tree, relative):
    source = repo / relative
    if not is_safe_source(repo, source):
        return
    target = source.resolve(strict=True).relative_to(repo.resolve())
    destination = tree / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.symlink_to(os.path.relpath(tree / target, destination.parent))


def _has_linked_parent(*, root, relative):
    return any((root / parent).is_symlink() for parent in relative.parents if parent.parts)


def _is_config(path, config_names):
    return any(fnmatch.fnmatch(Path(path).name, pattern) for pattern in config_names)


def _pin_configs_to_base(repo, tree, base_ref, config_names, *, working):
    base_files = run_tool(
        ["git", "ls-tree", "-r", "-z", "--name-only", base_ref], cwd=repo
    ).split("\0")
    base_configs = {name for name in base_files if name and _is_config(name, config_names)}
    for current, _, files in os.walk(tree):
        for file_name in files:
            path = Path(current) / file_name
            relative = path.relative_to(tree).as_posix()
            if relative not in base_configs and _is_config(relative, config_names):
                path.unlink()
    for name in sorted(base_configs):
        if working and _has_linked_parent(root=repo, relative=Path(name)):
            raise ToolError(f"{name} sits under a symlink in the working tree")
        text = run_tool(["git", "show", f"{base_ref}:{name}"], cwd=repo)
        _write_fresh_file(tree, name, text)


def _write_fresh_file(tree, name, text):
    """Write `text` at `name` in `tree` as a new regular file.

    A link at the destination is replaced. A link at a
    directory above it would carry the write out of the tree
    or onto another file, so it is refused.
    """
    parent = tree
    for part in Path(name).parent.parts:
        parent = parent / part
        if parent.is_symlink():
            raise ToolError(f"{name} sits under a symlink the branch committed: {part}")
    destination = tree / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink() or destination.exists():
        destination.unlink()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    with os.fdopen(os.open(destination, flags, 0o644), "w") as handle:
        handle.write(text)


@contextmanager
def gitignored_files_linked(repo_dir, tree, config_names):
    """`tree` with each gitignored path of the working tree at
    `repo_dir` linked to the repo's copy; the links are removed
    on exit, the folders made for them are kept.

    A wholly ignored folder is one link. A dependency or `.git`
    path, a name matching `config_names`, a path the tree
    already holds and a path under a link of the tree are left
    out, so no base-pinned config is loosened and no link is
    made inside a folder the tree links to the repo.
    """
    repo = Path(repo_dir)
    links = []
    try:
        for name in _gitignored_names(repo):
            if _is_linkable(tree, name, config_names) and is_safe_source(repo, repo / name):
                link = tree / name
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(repo / name)
                links.append(link)
        yield tree
    finally:
        for link in links:
            link.unlink()


def _gitignored_names(repo):
    listed = run_tool(
        ["git", "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--directory",
         "--", EXCLUDE_WORKTREES],
        cwd=repo,
    ).split("\0")
    return [name.rstrip("/") for name in listed if name]


def _is_linkable(tree, name, config_names):
    path = Path(name)
    is_excluded = bool({DEPENDENCY_DIRECTORY, ".git", ".worktrees"}.intersection(path.parts))
    if is_excluded or _is_config(name, config_names):
        return False
    link = tree / path
    if link.exists() or link.is_symlink():
        return False
    return not any((tree / parent).is_symlink() for parent in path.parents)


def _dependency_source(repo, source):
    is_task_link = repo.parent.name == ".worktrees" and source.parent == repo and source.is_symlink()
    if is_task_link:
        return provisioned_dependency(repo, source.name)
    if is_safe_source(repo, source):
        return source
    return None


def link_dependencies(*, repo, tree):
    links = []
    for current, directories, _ in os.walk(repo):
        directories[:] = [
            name for name in directories if name not in (".git", ".worktrees")
        ]
        if DEPENDENCY_DIRECTORY in directories:
            directories.remove(DEPENDENCY_DIRECTORY)
            source = Path(current) / DEPENDENCY_DIRECTORY
            dependency = _dependency_source(repo, source)
            if dependency is None:
                continue
            relative = source.relative_to(repo)
            if any((tree / parent).is_symlink() for parent in relative.parents):
                continue
            link = tree / relative
            link.parent.mkdir(parents=True, exist_ok=True)
            if not link.exists() and not link.is_symlink():
                link.symlink_to(dependency)
                links.append(link)
    return links


def _link_installed_node_tools(*, repo, tree):
    installed = NODE_TOOLS_BIN.parent
    if not installed.is_dir():
        return
    relative = _node_tools_path_in_checkout(repo, installed)
    if relative is None:
        return
    link = tree / relative
    if link.exists() or link.is_symlink():
        return
    if any((tree / parent).is_symlink() for parent in relative.parents):
        return
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(installed)


def _node_tools_path_in_checkout(repo, installed):
    repo = repo.resolve()
    if installed == LOCAL_NODE_MODULES and installed.is_relative_to(repo):
        return None
    source = run_command(
        ["git", "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-dir", "--git-common-dir"],
        cwd=installed.parent,
    )
    source_paths = source.stdout.splitlines()
    if source.returncode != 0 or len(source_paths) != 3:
        return None
    source_root, source_git_dir, source_common_dir = map(Path, source_paths)
    if source_git_dir.resolve() != source_common_dir.resolve():
        return None
    target = run_command(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=repo,
    )
    if target.returncode != 0 or Path(target.stdout.rstrip("\n")).resolve() != source_common_dir.resolve():
        return None
    source_path = installed.parent.resolve() / installed.name
    if not is_safe_source(source_root, source_path):
        return None
    try:
        return source_path.relative_to(source_root.resolve())
    except ValueError:
        return None
