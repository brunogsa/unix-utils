#!/usr/bin/env python3
import os
import sys


SHARD_PREFIX = "[SHARD] "
READ_PREFIX = "[READ] "
USAGE_ERROR = 2


def print_help():
    print("""check-read-receipt.py - Check a shard report reads every shard file

Fails a consistency shard whose child report lacks a [READ] <path> line
for any file gen-shard-manifest.py listed under that shard, so a skimmed
shard reads INCOMPLETE, never clean. Paths compare after normpath; reads
outside the shard are ignored and a repeated read counts once.

Usage:
  check-read-receipt.py <manifest-path> <shard-slug> <report-path>

stdin: unused
stdout: OK <slug>: n/n files read
        or INCOMPLETE <slug>: k/n files read, then MISSING <path> lines
        in manifest order
exit: 0 every shard file read, 1 a shard file unread,
      2 bad arguments, unknown slug or unreadable file (stderr)""")


def get_shard_paths(manifest_text, slug):
    shard_paths = None
    current_slug = None
    for line in manifest_text.splitlines():
        if line.startswith(SHARD_PREFIX):
            current_slug = line.removeprefix(SHARD_PREFIX).strip()
            if current_slug == slug:
                shard_paths = []
        elif shard_paths is not None and current_slug == slug and line.strip():
            shard_paths.append(os.path.normpath(line.strip()))
    return shard_paths


def get_read_paths(report_text):
    return {
        os.path.normpath(line.removeprefix(READ_PREFIX).strip())
        for line in report_text.splitlines()
        if line.startswith(READ_PREFIX)
    }


def format_receipt(slug, shard_paths, read_paths):
    missing_paths = [path for path in shard_paths if path not in read_paths]
    read_count = len(shard_paths) - len(missing_paths)
    if not missing_paths:
        return f"OK {slug}: {read_count}/{len(shard_paths)} files read", 0
    missing_lines = [f"MISSING {path}" for path in missing_paths]
    header = f"INCOMPLETE {slug}: {read_count}/{len(shard_paths)} files read"
    return "\n".join([header, *missing_lines]), 1


def read_text(path):
    with open(path, encoding="utf-8") as file:
        return file.read()


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    if len(args) != 3:
        print("Expected <manifest-path> <shard-slug> <report-path>. See --help.", file=sys.stderr)
        return USAGE_ERROR

    manifest_path, slug, report_path = args
    try:
        manifest_text = read_text(manifest_path)
        report_text = read_text(report_path)
    except (OSError, UnicodeDecodeError) as error:
        print(f"Cannot read input: {error}", file=sys.stderr)
        return USAGE_ERROR

    shard_paths = get_shard_paths(manifest_text, slug)
    if shard_paths is None:
        print(f"Shard slug {slug!r} not found in manifest {manifest_path}", file=sys.stderr)
        return USAGE_ERROR

    receipt, exit_code = format_receipt(slug, shard_paths, get_read_paths(report_text))
    print(receipt)
    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
