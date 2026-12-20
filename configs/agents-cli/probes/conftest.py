"""Put this directory on sys.path for the probe files.

pytest.ini sets --import-mode=importlib, which leaves the probe
files' own directory off sys.path, so without this they could
not import codex_probe_helpers.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
