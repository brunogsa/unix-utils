import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
if SCRIPTS.name == "mutants":
    SCRIPTS = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS.parent / "lib"))
