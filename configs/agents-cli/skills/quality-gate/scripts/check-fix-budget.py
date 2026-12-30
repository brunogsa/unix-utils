#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path

LIMITS = {"Low": 1, "Medium": 3, "High": 5, "Unknown": 0}


def print_help():
    print("""Check the optional fix budget before applying patches.

Usage: check-fix-budget.py --tier Low|Medium|High|Unknown --selection PATH --selected-ids PATH

--selection     JSON array of findings with a positive integer id, a nonblank
                patch name without surrounding whitespace and a kind of
                required, regression or inherited. Use one kind per patch.
--selected-ids  Matching finding IDs, one positive decimal integer per line.
                Each ID must appear once in each file.
--tier          Low allows 1 optional patch, Medium 3, High 5 and Unknown 0.

Print the tier, distinct regression and inherited patch count and limit.
Exit 0 within budget, 1 over budget or 2 for invalid input.""")


def selected_ids(text):
    ids = set()
    for number, line in enumerate(text.splitlines(), start=1):
        if not line.isascii() or not line.isdecimal():
            raise ValueError(f"--selected-ids line {number} requires a decimal ID")
        finding_id = int(line)
        if finding_id <= 0 or finding_id in ids:
            raise ValueError(f"--selected-ids line {number} requires a unique positive ID")
        ids.add(finding_id)
    return ids


def unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"Duplicate JSON field {key!r}")
        fields[key] = value
    return fields


def validate_finding(*, row, number):
    if not isinstance(row, dict):
        raise ValueError(f"Selection row {number} must be an object")
    unexpected = row.keys() ^ {"id", "patch", "kind"}
    if unexpected:
        raise ValueError(f"Selection row {number} has missing or extra fields {sorted(unexpected)}")
    finding_id = row["id"]
    if type(finding_id) is not int or finding_id <= 0:
        raise ValueError(f"Selection row {number} requires a positive integer id")
    patch = row["patch"]
    is_valid_patch = isinstance(patch, str) and patch and patch == patch.strip()
    if not is_valid_patch:
        raise ValueError(f"Finding {finding_id} requires a nonblank patch without surrounding whitespace")
    if row["kind"] not in ("required", "regression", "inherited"):
        raise ValueError(f"Finding {finding_id} kind must be required, regression or inherited")


def count_optional_patches(*, selection, expected_ids):
    rows = json.loads(selection, object_pairs_hook=unique_fields)
    if not isinstance(rows, list):
        raise ValueError("Selection must be a JSON array")
    ids = set()
    patch_kinds = {}
    for number, row in enumerate(rows, start=1):
        validate_finding(row=row, number=number)
        finding_id, patch, kind = row["id"], row["patch"], row["kind"]
        if finding_id in ids:
            raise ValueError(f"Duplicate finding id {finding_id}")
        ids.add(finding_id)
        if patch in patch_kinds and patch_kinds[patch] != kind:
            raise ValueError(f"Patch {patch!r} must have one kind")
        patch_kinds[patch] = kind
    if ids != expected_ids:
        raise ValueError(f"Selection and selected IDs differ for {sorted(ids ^ expected_ids)}")
    return sum(kind != "required" for kind in patch_kinds.values())


def read_input(*, path, option):
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        raise ValueError(f"Cannot read {option} {path}: {error}") from error


def main():
    if sys.argv[1:] == ["--help"]:
        print_help()
        return 0
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--tier", required=True, choices=LIMITS)
    parser.add_argument("--selection", required=True, type=Path)
    parser.add_argument("--selected-ids", required=True, type=Path)
    args = parser.parse_args()
    try:
        selection = read_input(path=args.selection, option="--selection")
        ids = selected_ids(read_input(path=args.selected_ids, option="--selected-ids"))
        used = count_optional_patches(selection=selection, expected_ids=ids)
    except json.JSONDecodeError as error:
        parser.error(f"Invalid selection JSON: {error}")
    except (ValueError, RecursionError) as error:
        parser.error(str(error))

    limit = LIMITS[args.tier]
    print(f"{args.tier} optional patches used {used}, limit {limit}")
    return int(used > limit)


if __name__ == "__main__":
    raise SystemExit(main())
