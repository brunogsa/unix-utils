#!/usr/bin/env python3

import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

from lib.hook_vendor_adapter import BLOCKING_EXIT_CODE, read_hook_call

SKILL_SCRIPTS = Path(__file__).resolve().parents[1] / "skills/mermaid-diagrams/scripts"
SUPPORTED_SUFFIXES = {".md", ".mmd"}
SNAPSHOT_LIFETIME_SECONDS = 24 * 60 * 60
CHECKER_TIMEOUT_SECONDS = 45


def get_edited_paths(call):
    cwd = Path(call.payload.get("cwd") or Path.cwd())
    return list(dict.fromkeys(
        cwd / name
        for tool_name, edit in call.edit_calls()
        if tool_name in {"Write", "Edit"}
        and isinstance(name := edit.get("file_path"), str)
        and Path(name).suffix.lower() in SUPPORTED_SUFFIXES
    ))


def get_snapshot_path(call):
    session_id = call.payload.get("session_id")
    tool_use_id = call.payload.get("tool_use_id")
    if not session_id or not tool_use_id:
        raise ValueError("expected session_id and tool_use_id for the pre-edit snapshot")

    folder = Path(tempfile.gettempdir()) / f"agent-cli-mermaid-{os.getuid()}"
    folder.mkdir(mode=0o700, exist_ok=True)
    status = folder.lstat()
    if not stat.S_ISDIR(status.st_mode) or status.st_uid != os.getuid() or status.st_mode & 0o077:
        raise OSError(f"expected a private Mermaid snapshot directory at {folder}")

    edit_key = json.dumps([call.vendor, session_id, tool_use_id])
    return folder / f"{fingerprint(edit_key)}.json"


def fingerprint(source):
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def get_blocks(*, paths, allow_unclosed):
    extractor_path = SKILL_SCRIPTS / "mermaid_blocks.py"
    spec = importlib.util.spec_from_file_location("mermaid_blocks", extractor_path)
    extractor = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(extractor)

    return [
        block
        for path in paths if path.is_file()
        for block in extractor.mermaid_blocks(
            path.read_text(encoding="utf-8"), str(path), allow_unclosed=allow_unclosed
        )
    ]


def save_snapshot(*, path, blocks):
    cutoff = time.time() - SNAPSHOT_LIFETIME_SECONDS
    for candidate in path.parent.glob("*.json"):
        try:
            if candidate.stat().st_mtime < cutoff:
                candidate.unlink()
        except FileNotFoundError:
            pass

    counts = Counter(fingerprint(block["source"]) for block in blocks)
    path.write_text(json.dumps(counts), encoding="utf-8")


def get_snapshot(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    finally:
        path.unlink(missing_ok=True)


def get_changed_blocks(*, before, after):
    remaining = Counter(before)
    changed = []
    for block in after:
        key = fingerprint(block["source"])
        if remaining[key]:
            remaining[key] -= 1
        else:
            changed.append(block)
    return changed


def check_changed_blocks(blocks):
    if not blocks:
        return 0

    checker = SKILL_SCRIPTS / "check-mermaid-complexity.py"
    result = subprocess.run(
        [sys.executable, str(checker), "--changed-blocks-json"],
        input=json.dumps(blocks),
        text=True,
        capture_output=True,
        timeout=CHECKER_TIMEOUT_SECONDS,
    )
    if result.returncode == 0:
        return 0

    report = "\n".join(output.strip() for output in (result.stdout, result.stderr) if output.strip())
    if report:
        print(report, file=sys.stderr)
    print(f"Mermaid complexity checker exited {result.returncode}.", file=sys.stderr)
    return BLOCKING_EXIT_CODE


def main():
    call = read_hook_call(sys.stdin)
    event = call.payload.get("hook_event_name")
    try:
        paths = get_edited_paths(call)
        if not paths:
            return 0

        snapshot = get_snapshot_path(call)
        if event == "PreToolUse":
            save_snapshot(path=snapshot, blocks=get_blocks(paths=paths, allow_unclosed=True))
            return 0

        before = get_snapshot(snapshot)
        after = get_blocks(paths=paths, allow_unclosed=False)
        if not after:
            return 0
        if before is None:
            raise ValueError("pre-edit snapshot missing. Run the Mermaid checker on the edited file")
        return check_changed_blocks(get_changed_blocks(before=before, after=after))
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"Mermaid complexity hook could not check this edit. {error}", file=sys.stderr)
        return 1 if event == "PreToolUse" else BLOCKING_EXIT_CODE


if __name__ == "__main__":
    sys.exit(main())
