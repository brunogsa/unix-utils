#!/usr/bin/env python3

import os
import sys
from pathlib import Path

checker = (
    Path(__file__).resolve().parents[1] / "skills/mermaid-diagrams/scripts/check-mermaid-complexity.py"
)
os.execv(sys.executable, [sys.executable, str(checker), *sys.argv[1:]])
