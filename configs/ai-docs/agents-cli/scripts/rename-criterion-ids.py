#!/usr/bin/env python3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "plan_tasks"))
import criterion_grammar  # noqa: E402


def print_help():
    print("""rename-criterion-ids.py - rename each legacy acceptance-criterion id to a user criterion id

A legacy acceptance-criterion id is the old criterion id form, the letters
that come before UTAC and DTAC in the grammar, a dash and a number.
It becomes the user criterion id with the same number, inside prose,
test annotations and code fences alike. An id that runs on from a longer
word is left unchanged.

Usage:
  rename-criterion-ids.py <file>...           list each rename, change nothing
  rename-criterion-ids.py --write <file>...   rewrite the files in place

stdin: none
stdout: without --write, one `path:line: old -> new` line per rename;
  with --write, one `path: count` line per file it rewrote
exit: 0 no legacy id found, or --write rewrote the files;
  1 renames listed and nothing changed;
  2 bad usage, a missing path, a directory or an unreadable file
  (no file is written)""")


def find_renames(text):
    renames = []
    for line_number, line in enumerate(text.split("\n"), start=1):
        for match in criterion_grammar.LEGACY_ID.finditer(line):
            renames.append((line_number, match.group(0), f"UTAC-{match.group(1)}"))
    return renames


def rename_all(text):
    return criterion_grammar.LEGACY_ID.sub(lambda match: f"UTAC-{match.group(1)}", text)


def read_documents(paths):
    documents = {}
    problems = []
    for path in paths:
        if not path.is_file():
            problems.append(f"{path}: not a file")
            continue
        try:
            with open(path, encoding="utf-8", newline="") as handle:
                documents[path] = handle.read()
        except (OSError, UnicodeDecodeError) as error:
            problems.append(f"{path}: {error}")
    return documents, problems


def rewrite_document(path, text, renames):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(rename_all(text))
    print(f"{path}: {len(renames)}")


def list_renames(path, renames):
    for line_number, old, new in renames:
        print(f"{path}:{line_number}: {old} -> {new}")


def split_arguments(args):
    should_write = "--write" in args
    names = [arg for arg in args if arg != "--write"]
    has_unknown_option = any(name.startswith("-") for name in names)
    if has_unknown_option or not names:
        return None
    return should_write, names


def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    parsed = split_arguments(args)
    if parsed is None:
        print("Expected one or more files and an optional --write. See --help.", file=sys.stderr)
        return 2
    should_write, names = parsed

    documents, problems = read_documents([Path(name) for name in names])
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 2

    has_listed_renames = False
    for path, text in documents.items():
        renames = find_renames(text)
        if not renames:
            continue
        if should_write:
            rewrite_document(path, text, renames)
        else:
            has_listed_renames = True
            list_renames(path, renames)
    return 1 if has_listed_renames else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
