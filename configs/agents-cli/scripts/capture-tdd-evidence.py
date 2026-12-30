#!/usr/bin/env python3
import argparse
import importlib.util
import os
import re
import stat
import subprocess
import sys
import time
from pathlib import Path

EVIDENCE_PATH = "/tmp/tdd-green-coder_evidences_{label}.txt"
KINDS = ("RED", "GREEN", "NEVER-RED")
TAIL_LINES = 40
ENTRY_HEADER = re.compile(rf"^=== ({'|'.join(KINDS)})\b")

# A label names a file under /tmp, so it may hold no path part.
LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

# The digest lives beside the hook that checks it, so a change
# to it reaches both sides at once.
STAMP_LIB = Path(__file__).resolve().parent.parent / "hooks" / "lib" / "tdd_evidence_stamp.py"


def load_stamp_lib():
    spec = importlib.util.spec_from_file_location("tdd_evidence_stamp", STAMP_LIB)
    assert spec is not None and spec.loader is not None, f"cannot load {STAMP_LIB}"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def get_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="capture-tdd-evidence.py", allow_abbrev=False,
        description="Run a check, append evidence and print the entry and stamp. Return the check's exit status.",
        epilog="Pass -- 'command' last. Use separate absolute --log paths for RED and GREEN. Bad input exits 2.",
    )
    parser.add_argument("--label", required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--kind", choices=KINDS)
    action.add_argument("--approve-temporary", action="store_true", help="Ask the verifier hook to approve this label's RED")
    parser.add_argument("--temporary", action="store_true", help="Replay a temporary bug check on RED and GREEN")
    parser.add_argument("--expect", help="Distinctive text of the failing assertion")
    parser.add_argument("--input", action="append", default=[], help="Absolute temporary script or data file, repeatable")
    parser.add_argument("--reason", help="Why permanent coverage is disproportionate or why tests never failed")
    parser.add_argument("--note", action="append", default=[])
    parser.add_argument("--log", type=Path, help="Save full output and record its SHA-256")
    parser.add_argument("command", nargs="?")
    return parser


def parse_arguments(argv: list[str]) -> argparse.Namespace:
    parser = get_parser()
    arguments = parser.parse_args(argv)
    if not LABEL.fullmatch(arguments.label):
        parser.error(f"--label {arguments.label!r} must hold only letters, digits, '.', '_' or '-'")
    if arguments.approve_temporary:
        if argv != ["--approve-temporary", "--label", arguments.label]:
            parser.error("run --approve-temporary --label LABEL alone")
        return arguments
    if arguments.command is None:
        parser.error("provide -- 'command'")
    validate_temporary_options(parser, arguments)
    if arguments.kind == "NEVER-RED" and not arguments.reason:
        parser.error("--kind NEVER-RED needs --reason naming why the tests never failed")
    return arguments


def validate_temporary_options(parser: argparse.ArgumentParser, arguments: argparse.Namespace) -> None:
    if not arguments.temporary:
        if arguments.input or arguments.expect is not None:
            parser.error("--input and --expect need --temporary")
        return
    if arguments.kind == "NEVER-RED" or not arguments.log:
        parser.error("--temporary needs RED or GREEN with --log")
    if arguments.note:
        parser.error("use --reason for temporary checks")


def get_entry(
    *, arguments: argparse.Namespace, exit_code: int, output: str, finished_at: str, log_digest_line: str | None
) -> str:
    reason = f" {arguments.reason}" if arguments.kind == "NEVER-RED" else ""
    lines = [
        f"=== {arguments.kind} {finished_at}{reason} ===",
        f"command: {arguments.command}",
        *([arguments.temporary_line] if arguments.temporary else []),
        *[f"note: {note}" for note in arguments.note],
        *([log_digest_line] if log_digest_line is not None else []),
        f"exit: {exit_code}",
        *output.splitlines()[-TAIL_LINES:],
    ]
    return "\n".join(lines) + "\n"


def open_evidence(evidence: Path) -> int:
    # /tmp is shared, so another local user could plant a
    # symlink, a hardlink to one of our files, or a file of
    # their own here to make the append land where they chose.
    descriptor = os.open(evidence, os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    status = os.fstat(descriptor)
    is_own_lone_file = stat.S_ISREG(status.st_mode) and status.st_nlink == 1 and status.st_uid == os.getuid()
    if not is_own_lone_file:
        os.close(descriptor)
        raise PermissionError(f"{evidence} is not a regular file of ours with a single link")
    return descriptor


def find_entry_recording_log(descriptor: int, log_digest_line: str) -> str | None:
    size = os.fstat(descriptor).st_size
    evidence_text = os.pread(descriptor, size, 0).decode("utf-8", errors="replace")
    entry_header = None
    for line in evidence_text.splitlines():
        if ENTRY_HEADER.match(line):
            entry_header = line
        elif line == log_digest_line and entry_header is not None:
            return entry_header
    return None


def get_log_reuse_refusal(*, descriptor: int, log_path: Path, new_log: bytes, stamp_lib) -> str | None:
    try:
        existing_log = log_path.read_bytes()
    except FileNotFoundError:
        return None
    if existing_log == new_log:
        return None
    earlier_entry = find_entry_recording_log(descriptor, stamp_lib.format_log_digest_line(existing_log))
    if earlier_entry is None:
        return None
    return (
        f"capture-tdd-evidence.py: refusing to overwrite {log_path}: the earlier entry "
        f"{earlier_entry!r} records its sha256, and this run's output differs. "
        f"Pass a --log path of its own."
    )


def append_entry(descriptor: int, entry: str) -> None:
    # A file a hand edit left without a final newline would glue
    # this header onto its last line, where no reader finds it.
    size = os.fstat(descriptor).st_size
    has_open_line = size > 0 and os.pread(descriptor, 1, size - 1) != b"\n"
    os.write(descriptor, (("\n" if has_open_line else "") + entry).encode("utf-8"))


def save_temporary_log(path: Path, log: bytes) -> None:
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    except FileExistsError:
        descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, "rb") as source:
            status = os.fstat(descriptor)
            is_private = status.st_uid == os.getuid() and status.st_mode & 0o077 == 0
            if not is_private or not stat.S_ISREG(status.st_mode) or status.st_nlink != 1:
                raise PermissionError("temporary logs must be private regular files with one link")
            if source.read(len(log) + 1) != log:
                raise ValueError("use a fresh --log file for the temporary run")
        return
    with os.fdopen(descriptor, "wb") as destination:
        destination.write(log)


def save_log(arguments: argparse.Namespace, *, descriptor: int, log: bytes, stamp_lib) -> None:
    if arguments.temporary:
        save_temporary_log(arguments.log, log)
        return
    refusal = get_log_reuse_refusal(
        descriptor=descriptor, log_path=arguments.log, new_log=log, stamp_lib=stamp_lib
    )
    if refusal is not None:
        raise ValueError(refusal)
    arguments.log.write_bytes(log)


def capture(arguments: argparse.Namespace, descriptor: int, stamp_lib) -> int:
    run = subprocess.run(
        ["bash", "-c", arguments.command],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    output = run.stdout.decode("utf-8", errors="replace")
    if arguments.temporary:
        current = stamp_lib.get_temporary_check(arguments, Path.cwd())
        if current != arguments.check:
            raise ValueError("the worktree, HEAD or temporary inputs changed during capture")
    else:
        output = output.replace("\r\n", "\n").replace("\r", "\n")
    finished_at = time.strftime("%a %b %d %H:%M:%S %z %Y")
    log_digest_line = None
    if arguments.log is not None:
        log = run.stdout if arguments.temporary else output.encode("utf-8")
        save_log(arguments, descriptor=descriptor, log=log, stamp_lib=stamp_lib)
        log_digest_line = stamp_lib.format_log_digest_line(log)

    entry = get_entry(
        arguments=arguments,
        exit_code=run.returncode,
        output=output,
        finished_at=finished_at,
        log_digest_line=log_digest_line,
    )
    append_entry(descriptor, entry)
    print(entry, end="")
    print(stamp_lib.format_stamp_line(arguments.kind, stamp_lib.get_entry_digest(entry)))
    return run.returncode if run.returncode >= 0 else 128 - run.returncode


def main(argv: list[str]) -> int:
    arguments = parse_arguments(argv)
    stamp_lib = load_stamp_lib()
    evidence = Path(EVIDENCE_PATH.format(label=arguments.label))
    try:
        if arguments.approve_temporary:
            stamp_lib.confirm_temporary_approval(evidence, arguments.label)
            print(f"Verifier approval recorded for {arguments.label}")
            return 0
        if arguments.temporary:
            arguments.check = stamp_lib.get_temporary_check(arguments, Path.cwd())
            arguments.temporary_line = stamp_lib.format_temporary_line(arguments)
        descriptor = open_evidence(evidence)
        try:
            return capture(arguments, descriptor, stamp_lib)
        finally:
            os.close(descriptor)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"capture-tdd-evidence.py: refusing to append to {evidence}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
