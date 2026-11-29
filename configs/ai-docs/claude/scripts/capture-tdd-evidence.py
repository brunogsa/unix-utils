#!/usr/bin/env python3
"""capture-tdd-evidence.py - run a tdd-coder Verification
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
  --log     also save the full output to this path

Input:  the command runs under `bash -c`, inheriting stdin.
Output: the entry on stdout, then
        `evidence-stamp: <KIND> <sha256>` as the last line.
        The entry is appended to
        /tmp/tdd-coder_evidences_<run-label>.txt.
Exit:   the command's own exit code, 128 + N when signal N
        killed it, or 2 on bad usage with nothing written.
"""

import argparse
import importlib.util
import re
import subprocess
import sys
import time
from pathlib import Path

EVIDENCE_PATH = "/tmp/tdd-coder_evidences_{label}.txt"
KINDS = ("RED", "GREEN", "NEVER-RED")
TAIL_LINES = 40

# A label names a file under /tmp, so it may hold no path part.
LABEL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

# The digest lives beside the hook that checks it, so a change
# to it reaches both sides at once.
STAMP_LIB = Path(__file__).resolve().parent.parent / "hooks" / "lib" / "tdd_evidence_stamp.py"


def load_stamp_lib():
    spec = importlib.util.spec_from_file_location("tdd_evidence_stamp", STAMP_LIB)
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


def get_entry(*, arguments: argparse.Namespace, exit_code: int, output: str, finished_at: str) -> str:
    reason = f" {arguments.reason}" if arguments.kind == "NEVER-RED" else ""
    lines = [
        f"=== {arguments.kind} {finished_at}{reason} ===",
        f"command: {arguments.command}",
        *[f"note: {note}" for note in arguments.note],
        f"exit: {exit_code}",
        *output.splitlines()[-TAIL_LINES:],
    ]
    return "\n".join(lines) + "\n"


def append_entry(evidence: Path, entry: str) -> None:
    # A file a hand edit left without a final newline would glue
    # this header onto its last line, where no reader finds it.
    prior = evidence.read_text(encoding="utf-8") if evidence.exists() else ""
    separator = "\n" if prior and not prior.endswith("\n") else ""
    with evidence.open("a", encoding="utf-8") as handle:
        handle.write(separator + entry)


def main(argv: list[str]) -> int:
    arguments = parse_arguments(argv)
    stamp_lib = load_stamp_lib()
    run = subprocess.run(
        ["bash", "-c", arguments.command],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        check=False,
    )
    finished_at = time.strftime("%a %b %d %H:%M:%S %z %Y")
    if arguments.log is not None:
        arguments.log.write_text(run.stdout, encoding="utf-8")

    entry = get_entry(arguments=arguments, exit_code=run.returncode, output=run.stdout, finished_at=finished_at)
    append_entry(Path(EVIDENCE_PATH.format(label=arguments.label)), entry)
    print(entry, end="")
    print(stamp_lib.format_stamp_line(arguments.kind, stamp_lib.get_entry_digest(entry)))
    return run.returncode if run.returncode >= 0 else 128 - run.returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
