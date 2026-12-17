import json
from pathlib import Path
import subprocess
import sys


SCRIPT = Path(__file__).parents[1] / "get-manual-evidence.py"


def test_discovers_current_and_legacy_manual_evidence_only_at_checkout_root(tmp_path):
    for name in ("evidence_fix.md", "evidence_with space.md", "manual-tests-evidences.md", "delivery-report_fix.md"):
        (tmp_path / name).touch()
    (tmp_path / "evidence_directory.md").mkdir()
    (tmp_path / "evidence_directory.md" / "evidence_nested.md").touch()
    result = subprocess.run([sys.executable, SCRIPT, tmp_path], check=True, text=True, capture_output=True)
    assert json.loads(result.stdout) == ["evidence_fix.md", "evidence_with space.md", "manual-tests-evidences.md"]
