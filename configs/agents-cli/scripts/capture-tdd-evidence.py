#!/usr/bin/env python3
"""capture-tdd-evidence.py - run a tdd-green-coder Verification
command and append the evidence entry that run produced.

A hand-typed entry can carry any timestamp and exit code. This
script writes the header time, the `exit:` line and the output
tail from the run it just made. It then prints an
`evidence-stamp:` line with the entry's sha256, which the
commit-evidence hook matches.

Usage:
  capture-tdd-evidence.py --label <run-label>
      --kind RED|GREEN|NEVER-RED [--reason <text>]
      [--note <text>]... [--log <path>] -- '<shell command>'

  --reason  required for NEVER-RED: why the tests never
            failed, written into its header
  --note    one `note:` line under the command, such as the
            file declaring the runner; repeatable
  --log     also save the full output to this path, and
            record its sha256 as a `log-sha256:` line above
            the `exit:` line

Input:  the command runs under `bash -c`, inheriting stdin.
Output: the entry on stdout, then
        `evidence-stamp: <KIND> <sha256>` as the last line.
        The entry is appended to
        /tmp/tdd-green-coder_evidences_<run-label>.txt.
Exit:   the command's own exit code, 128 + N when signal N
        killed it, or 2 with nothing run or written on bad
        usage or on an evidence path that is a symlink, a
        hardlink, no regular file, or another user's file.
        Also 2, with the command run but nothing written, when
        --log names a file an earlier entry's log-sha256 still
        records and this run's output differs from it.
"""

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


def parse_arguments(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="capture-tdd-evidence.py")
    parser.add_argument("--label", required=True)
    parser.add_argument("--kind", required=True, choices=KINDS)
    parser.add_argument("--reason")
    parser.add_argument("--note", action="append", default=[])
    parser.add_argument("--log", type=Path)
    parser.add_argument("command")
    arguments = parser.parse_args(argv)
    if not LABEL.match(arguments.label):
        parser.error(f"--label {arguments.label!r} must hold only letters, digits, '.', '_' or '-'")
    if arguments.kind == "NEVER-RED" and not arguments.reason:
        parser.error("--kind NEVER-RED needs --reason naming why the tests never failed")
    return arguments


def get_entry(
    *, arguments: argparse.Namespace, exit_code: int, output: str, finished_at: str, log_digest_line: str | None
) -> str:
    reason = f" {arguments.reason}" if arguments.kind == "NEVER-RED" else ""
    lines = [
        f"=== {arguments.kind} {finished_at}{reason} ===",
        f"command: {arguments.command}",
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


def main(argv: list[str]) -> int:
    arguments = parse_arguments(argv)
    stamp_lib = load_stamp_lib()
    evidence = Path(EVIDENCE_PATH.format(label=arguments.label))
    try:
        descriptor = open_evidence(evidence)
    except OSError as error:
        print(f"capture-tdd-evidence.py: refusing to append to {evidence}: {error}", file=sys.stderr)
        return 2

    run = subprocess.run(
        ["bash", "-c", arguments.command],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        check=False,
    )
    finished_at = time.strftime("%a %b %d %H:%M:%S %z %Y")
    log_digest_line = None
    if arguments.log is not None:
        log = run.stdout.encode("utf-8")
        refusal = get_log_reuse_refusal(
            descriptor=descriptor, log_path=arguments.log, new_log=log, stamp_lib=stamp_lib
        )
        if refusal is not None:
            os.close(descriptor)
            print(refusal, file=sys.stderr)
            return 2
        arguments.log.write_bytes(log)
        log_digest_line = stamp_lib.format_log_digest_line(log)

    entry = get_entry(
        arguments=arguments,
        exit_code=run.returncode,
        output=run.stdout,
        finished_at=finished_at,
        log_digest_line=log_digest_line,
    )
    append_entry(descriptor, entry)
    os.close(descriptor)
    print(entry, end="")
    print(stamp_lib.format_stamp_line(arguments.kind, stamp_lib.get_entry_digest(entry)))
    return run.returncode if run.returncode >= 0 else 128 - run.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
