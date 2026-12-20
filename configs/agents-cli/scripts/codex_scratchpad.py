import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from codex_subagents import THREAD_ID_PATTERN


def _checkout_root(script_path: Path) -> Path:
    scripts_dir = script_path.resolve().parent
    if scripts_dir.name == "mutants":
        scripts_dir = scripts_dir.parent
    return scripts_dir.parent


sys.path.insert(0, str(_checkout_root(Path(__file__))))

if TYPE_CHECKING:
    import trusted_scratchpad
else:
    from hooks.lib import trusted_scratchpad

CODEX_SCRATCH_ROOT = Path("/tmp/agent-cli/codex")
PRIVATE_DIR_MODE = 0o700
TASKLIST_FILENAME = "tasklist.md"


def scratchpad_path(thread_id, root=CODEX_SCRATCH_ROOT):
    if not isinstance(thread_id, str) or not THREAD_ID_PATTERN.fullmatch(thread_id):
        return None
    return root / thread_id / "scratchpad"


def durable_tasklist_path(thread_id):
    if not isinstance(thread_id, str) or not THREAD_ID_PATTERN.fullmatch(thread_id):
        return None
    return Path.home() / ".codex" / "tasks" / thread_id / TASKLIST_FILENAME


def legacy_sessions(root, thread_id):
    if not root.is_dir():
        return []
    return [
        project / thread_id for project in root.iterdir()
        if project.name.startswith("-") and not project.is_symlink()
        and (project / thread_id / "scratchpad").is_dir()
    ]


def reuse_legacy_scratchpad(scratchpad):
    session = scratchpad.parent
    if session.exists() or session.is_symlink():
        return

    matches = legacy_sessions(session.parent, session.name)
    if len(matches) > 1:
        paths = ", ".join(str(match) for match in sorted(matches))
        raise OSError(f"Multiple legacy scratchpads for Codex session {session.name}: {paths}")
    if matches:
        try:
            session.symlink_to(matches[0].relative_to(session.parent), target_is_directory=True)
        except FileExistsError:
            pass


def note_untrusted_file(path, reason):
    print(f"Codex tasklist: skipped {path}: {reason}", file=sys.stderr)


def legacy_scratchpad_alias_is_valid(session):
    target = session.readlink()
    if len(target.parts) != 2 or not target.parts[0].startswith("-"):
        return False
    project = session.parent / target.parts[0]
    return target.name == session.name and not project.is_symlink() and not (project / target.name).is_symlink()


def open_legacy_scratchpad(scratchpad, *, note_skipped):
    try:
        reuse_legacy_scratchpad(scratchpad)
        session = scratchpad.parent
        if session.is_symlink() and not legacy_scratchpad_alias_is_valid(session):
            note_skipped(session, "an unexpected scratchpad alias")
            return None
        return trusted_scratchpad.open_trusted_dir(scratchpad, note_skipped=note_skipped)
    except OSError as error:
        note_skipped(scratchpad, error)
        return None


def read_legacy_tasklist(scratchpad, *, note_skipped=note_untrusted_file):
    directory = open_legacy_scratchpad(scratchpad, note_skipped=note_skipped)
    if directory is None:
        return None
    try:
        path = scratchpad / TASKLIST_FILENAME
        return trusted_scratchpad.read_trusted_file(directory, path, note_skipped=note_skipped)
    finally:
        os.close(directory)


def read_session_tasklist(durable, *, scratchpad):
    try:
        return durable, durable.read_bytes()
    except FileNotFoundError:
        contents = read_legacy_tasklist(scratchpad)
        return (scratchpad / TASKLIST_FILENAME, contents) if contents is not None else (durable, None)


def make_private_dirs(path):
    missing = []
    for directory in (path, *path.parents):
        if directory.exists() or directory.is_symlink():
            break
        missing.append(directory)

    for directory in reversed(missing):
        try:
            directory.mkdir(mode=PRIVATE_DIR_MODE)
        except FileExistsError:
            continue
        directory.chmod(PRIVATE_DIR_MODE)

    if not path.is_dir():
        raise NotADirectoryError(f"{path} is not a directory")


def read_thread_id(args, stdin, session_start):
    if session_start:
        payload = json.load(stdin)
        return payload.get("session_id") if isinstance(payload, dict) else None
    return args[0] if len(args) == 1 else None


def main(args, stdin, root=CODEX_SCRATCH_ROOT):
    session_start = args == ["--session-start"]
    try:
        scratchpad = scratchpad_path(read_thread_id(args, stdin, session_start), root)
        if scratchpad is None:
            raise ValueError("Expected a Codex session ID")
        reuse_legacy_scratchpad(scratchpad)
        make_private_dirs(scratchpad)
    except (OSError, ValueError) as error:
        message = f"Could not prepare the Codex scratchpad. {error}"
        if session_start:
            print(json.dumps({"systemMessage": message}))
            return 0
        print(message, file=sys.stderr)
        return 1
    if not session_start:
        print(scratchpad)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], sys.stdin))
