#!/usr/bin/env python3
import argparse
from pathlib import Path


parser = argparse.ArgumentParser(description="Print the canonical path of an authoring template.")
parser.add_argument("kind", choices=("spec", "plan"))
kind = parser.parse_args().kind
formats = Path(__file__).resolve().parents[1] / "formats"
template = formats / kind / "assets" / f"{kind}-template.md"
if not template.is_file():
    parser.error(f"missing authoring template: {template}")
print(template)
