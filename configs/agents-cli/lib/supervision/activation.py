import fcntl
import hashlib
import os
from pathlib import Path
import subprocess

from .checkpoint import CheckpointError, _private_file, _private_root


STATE_ROOT = Path.home() / ".local/state/agent-cli/supervision"
INSTALLATION = Path(__file__).resolve().parents[4]
APPROVAL = "approved-revision"


_ROOT = "configs/agents-cli/"
_PATHS = (
    "hooks/supervise-execution.py", "hooks/run-session-stop-checks.py",
    "hooks/check-unfinished-implement-units.py", "hooks/report-execution-state.py",
    "hooks/lib", "lib/supervision", "lib/review", "scripts/quality_metrics",
    "skills/implement/scripts/implement-loop-state.py", "skills/implement/scripts",
)
_ERRORS = (CheckpointError, OSError, subprocess.SubprocessError, ValueError)


def _git(*args: str) -> bytes:
    result = subprocess.run(
        ["/usr/bin/git", "--no-replace-objects", "--git-dir=.git", *args],
        cwd=INSTALLATION, env={}, capture_output=True, check=True, timeout=1,
    )
    return result.stdout


def installed_revision() -> bytes:
    return _git("rev-parse", "--verify", "HEAD^{commit}")


def _matches_blob(*, content: bytes, header: bytes) -> bool:
    blob = f"blob {len(content)}\0".encode() + content
    identifier = header.split()[-1]
    digest = hashlib.sha256 if len(identifier) == 64 else hashlib.sha1
    return digest(blob).hexdigest().encode() == identifier


def _tree(revision: bytes, paths: list[str]) -> dict[Path, bytes]:
    tree = _git("ls-tree", "-rz", revision.decode().strip(), "--", *paths)
    tracked = {}
    for entry in tree.rstrip(b"\0").split(b"\0"):
        header, name = entry.split(b"\t", 1)
        tracked[INSTALLATION / os.fsdecode(name)] = header
    return tracked


def _matches_regular(path: Path, header: bytes) -> bool:
    if not header.startswith(b"100") or path.resolve() != path or not path.is_file():
        return False
    return _matches_blob(content=path.read_bytes(), header=header)


def _matches_source(*, path: Path, header: bytes, revision: bytes) -> bool:
    if not header.startswith(b"120000 "):
        return _matches_regular(path, header)
    if path.parent.resolve() != path.parent or not path.is_symlink():
        return False
    link = os.readlink(path)
    if os.path.isabs(link) or not _matches_blob(content=os.fsencode(link), header=header):
        return False
    target = Path(os.path.abspath(path.parent / link))
    relative = target.relative_to(INSTALLATION)
    if path.resolve(strict=True) != target:
        return False
    pinned = _tree(revision, [str(relative)])
    return _matches_regular(target, pinned.get(target, b""))


def _sources_match(revision: bytes, *, publication_plan: bool = False) -> bool:
    paths = [_ROOT + name for name in _PATHS]
    if publication_plan:
        paths.extend((_ROOT + "scripts/parse-fences.py", _ROOT + "scripts/plan_tasks"))
    tracked = _tree(revision, paths)
    for path, header in tracked.items():
        if path.suffix == ".py" and not _matches_source(path=path, header=header, revision=revision):
            return False
    for name in paths:
        module = INSTALLATION / name
        if module.parent.resolve() != module.parent or module.is_symlink():
            return False
        sources = [module] if module.suffix else module.glob("*.py")
        if any(path not in tracked for path in sources):
            return False
    return bool(tracked)


def _matches_installation(revision: bytes, *, publication_plan: bool = False) -> bool:
    if INSTALLATION != Path.home() / "unix-utils" or revision != installed_revision():
        return False
    return _sources_match(revision, publication_plan=publication_plan)


def is_active(*, publication_plan: bool = False) -> bool:
    try:
        with _private_root(STATE_ROOT) as directory:
            with _private_file(directory=directory, name=APPROVAL) as descriptor:
                approved = os.read(descriptor, 66)
        return _matches_installation(approved, publication_plan=publication_plan)
    except _ERRORS:
        return False


def _approve(directory: int, pin: bytes) -> None:
    (STATE_ROOT / "checkpoints").mkdir(mode=0o700, exist_ok=True)
    if not _matches_installation(pin):
        return
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW
    with _private_file(directory=directory, name=APPROVAL, flags=flags) as descriptor:
        os.write(descriptor, pin)
        os.fsync(descriptor)


def _revoke(directory: int, pin: bytes) -> None:
    with _private_file(directory=directory, name=APPROVAL) as descriptor:
        if os.read(descriptor, 66) == pin:
            os.unlink(APPROVAL, dir_fd=directory)


def set_approval(*, revision: str, activate: bool) -> bool:
    pin = (revision + "\n").encode()
    try:
        if activate:
            if not _matches_installation(pin):
                return is_active()
            STATE_ROOT.mkdir(parents=True, mode=0o700, exist_ok=True)
        with _private_root(STATE_ROOT) as directory:
            fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if activate:
                _approve(directory, pin)
            else:
                _revoke(directory, pin)
            os.fsync(directory)
    except _ERRORS:
        pass
    return is_active()
