#!/usr/bin/env python3
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description="List manual evidence files at the checkout root as JSON.")
    parser.add_argument("checkout", type=Path)
    checkout = parser.parse_args().checkout
    if not checkout.is_dir():
        parser.error(f"checkout is not a directory: {checkout}")
    sources = [*checkout.glob("evidence_*.md"), checkout / "manual-tests-evidences.md"]
    print(json.dumps(sorted(path.name for path in sources if path.is_file()), ensure_ascii=False))


if __name__ == "__main__":
    main()
