import subprocess
from pathlib import Path


def _nearest_existing_folder(path):
    folder = path
    while not folder.is_dir():
        folder = folder.parent
    return folder


def _checkout_roots(folder):
    try:
        result = subprocess.run(
            ["git", "-C", str(folder), "rev-parse", "--path-format=absolute", "--show-toplevel", "--git-common-dir"],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return None
    lines = result.stdout.splitlines()
    if result.returncode != 0 or len(lines) != 2:
        return None
    worktree_root, common_git_dir = lines
    return Path(worktree_root).resolve(), Path(common_git_dir).resolve().parent


def installed_path(path):
    path = Path(path)
    if path.exists():
        return path
    roots = _checkout_roots(_nearest_existing_folder(path.resolve()))
    if roots is None:
        return path
    worktree_root, main_root = roots
    try:
        relative = path.resolve().relative_to(worktree_root)
    except ValueError:
        return path
    main_copy = main_root / relative
    return main_copy if main_copy.exists() else path
