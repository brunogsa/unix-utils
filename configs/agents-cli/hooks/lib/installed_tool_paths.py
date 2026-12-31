import hashlib
import os
import stat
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


def private_install(package):
    checkout = Path(__file__).resolve().parents[4]
    info = checkout.stat()
    key = hashlib.sha256(os.fsencode(package))
    key.update(f":{info.st_dev}:{info.st_ino}".encode())
    inputs = {}
    for name in ("package.json", "npm-shrinkwrap.json"):
        source = package / name
        if source.resolve() != source or not source.is_file():
            raise ValueError(f"{source} must be a regular local file")
        contents = source.read_bytes()
        key.update(hashlib.sha256(contents).digest())
        inputs[name] = contents
    cache = Path.home().resolve() / ".agents-cli-node-tools"
    if cache.is_relative_to(checkout) or ".git" in cache.parts:
        raise ValueError(f"{cache} must be outside the checkout and Git metadata")
    return cache / key.hexdigest(), inputs


def require_private_directory(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError(f"{path} must be a direct directory")
    if info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError(f"{path} must be accessible only to its owner")


def _prepared_modules(package):
    try:
        prefix, inputs = private_install(package)
        require_private_directory(prefix.parent)
        require_private_directory(prefix)
        if not stat.S_ISREG((prefix / ".ready").lstat().st_mode):
            return None
        for name, contents in inputs.items():
            copied = prefix / name
            if not stat.S_ISREG(copied.lstat().st_mode) or copied.read_bytes() != contents:
                return None
        modules = prefix / "node_modules"
        return modules if stat.S_ISDIR(modules.lstat().st_mode) else None
    except (OSError, ValueError):
        return None


def installed_path(path):
    path = Path(path)
    if path.exists():
        return path
    prepared = _prepared_modules(path.parent)
    if prepared is not None:
        return prepared
    roots = _checkout_roots(_nearest_existing_folder(path.resolve()))
    if roots:
        worktree_root, main_root = roots
        if path.resolve().is_relative_to(worktree_root):
            main_copy = main_root / path.resolve().relative_to(worktree_root)
            if main_copy.exists():
                return main_copy
    return path
