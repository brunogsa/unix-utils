import json
import sys
from pathlib import Path

from codex_subagents import THREAD_ID_PATTERN

CODEX_SCRATCH_ROOT = Path("/tmp/agent-cli/codex")
PRIVATE_DIR_MODE = 0o700


def scratchpad_path(thread_id, root=CODEX_SCRATCH_ROOT):
    if not isinstance(thread_id, str) or not THREAD_ID_PATTERN.fullmatch(thread_id):
        return None
    return root / thread_id / "scratchpad"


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
