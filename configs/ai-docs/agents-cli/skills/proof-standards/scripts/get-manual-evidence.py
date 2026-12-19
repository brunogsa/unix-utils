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
    proofs = sorted(path.name for path in checkout.glob("proof_*.md") if path.is_file())

    # Legacy evidence_*.md names: drop after 2027-03-18, once
    # old checkouts are merged.
    legacy = [*checkout.glob("evidence_*.md"), checkout / "manual-tests-evidences.md"]
    legacy_names = sorted(path.name for path in legacy if path.is_file())
    print(json.dumps([*proofs, *legacy_names], ensure_ascii=False))


if __name__ == "__main__":
    main()
