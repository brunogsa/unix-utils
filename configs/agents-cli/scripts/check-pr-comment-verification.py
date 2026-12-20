"""Check coverage of the requested PR reply targets."""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path


def is_nonblank_string(value):
    return isinstance(value, str) and bool(value.strip())


def load_array(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path} must contain a JSON array")
    return data


def load_targets(path):
    targets = load_array(path)
    if not targets or not all(map(is_nonblank_string, targets)):
        raise ValueError(f"{path} must contain a nonempty array of nonblank target IDs")
    if len(set(targets)) != len(targets):
        raise ValueError(f"{path} contains duplicate target IDs")
    return targets


def group_results(results):
    grouped = defaultdict(list)
    malformed = []
    for index, row in enumerate(results, start=1):
        target_id = row.get("target_id") if isinstance(row, dict) else None
        if not is_nonblank_string(target_id):
            malformed.append(index)
            continue
        grouped[target_id].append(row)
    return grouped, malformed


def is_valid_result(rows):
    if len(rows) != 1:
        return False
    row = rows[0]
    return row.get("status") in ("solved", "not solved") and is_nonblank_string(
        row.get("evidence")
    )


def check_coverage(targets, grouped_results):
    summary = {"verified": [], "retry": [], "unexpected": []}
    expected = set(targets)
    summary["unexpected"] = [target_id for target_id in grouped_results if target_id not in expected]
    for target_id in targets:
        rows = grouped_results.get(target_id, [])
        if is_valid_result(rows):
            summary["verified"].append(rows[0])
        else:
            summary["retry"].append(target_id)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--targets", required=True, type=Path)
    parser.add_argument("--results", required=True, type=Path)
    args = parser.parse_args()

    try:
        targets = load_targets(args.targets)
        results = load_array(args.results)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2

    grouped_results, malformed = group_results(results)
    for index in malformed:
        print(f"Result row {index} must contain a nonblank target_id", file=sys.stderr)
    summary = check_coverage(targets, grouped_results)
    print(json.dumps(summary))
    return int(bool(summary["retry"] or summary["unexpected"] or malformed))


if __name__ == "__main__":
    sys.exit(main())
