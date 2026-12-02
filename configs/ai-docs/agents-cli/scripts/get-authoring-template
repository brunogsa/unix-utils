#!/usr/bin/env python3
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description="Print the canonical path of an authoring template.")
parser.add_argument("kind", choices=("spec", "plan"))
kind = parser.parse_args().kind
skills = Path(__file__).resolve().parents[1] / "skills"
template = skills / f"{kind}-authoring-standards" / "assets" / f"{kind}-template.md"
if not template.is_file():
    parser.error(f"missing authoring template: {template}")
print(template)
