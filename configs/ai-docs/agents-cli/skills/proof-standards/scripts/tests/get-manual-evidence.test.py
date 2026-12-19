import json
import runpy
from pathlib import Path
import subprocess
import sys


SCRIPT = Path(__file__).parents[1] / "get-manual-evidence.py"


def test_keeps_unicode_legacy_file_names_and_excludes_legacy_directories(tmp_path, monkeypatch, capsys):
    (tmp_path / "evidence_revisão.md").touch()
    (tmp_path / "evidence_directory.md").mkdir()
    (tmp_path / "manual-tests-evidences.md").mkdir()
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), str(tmp_path)])

    evidence = runpy.run_path(str(SCRIPT), run_name="get-manual-evidence")
    evidence["main"]()

    assert capsys.readouterr().out == '["evidence_revisão.md"]\n'


def test_discovers_proof_files_first_then_legacy_manual_evidence_only_at_checkout_root(tmp_path):
    names = (
        "proof_fix.md", "proof_with space.md", "evidence_old.md", "manual-tests-evidences.md", "delivery-report_fix.md",
    )
    for name in names:
        (tmp_path / name).touch()
    (tmp_path / "proof_directory.md").mkdir()
    (tmp_path / "proof_directory.md" / "proof_nested.md").touch()
    result = subprocess.run([sys.executable, SCRIPT, tmp_path], check=True, text=True, capture_output=True)
    assert json.loads(result.stdout) == ["proof_fix.md", "proof_with space.md", "evidence_old.md", "manual-tests-evidences.md"]
