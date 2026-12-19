import json
import runpy
from pathlib import Path
import subprocess
import sys
import pytest


SCRIPT = Path(__file__).parents[1] / "get-manual-evidence.py"


@pytest.mark.parametrize("manual_file", [False, True], ids=["manual-directory", "manual-file"])
def test_discovers_root_proofs_and_unicode_legacy_files_but_excludes_directories(
    tmp_path, monkeypatch, capsys, manual_file,
):
    (tmp_path / "proof_fix.md").touch()
    (tmp_path / "proof_directory.md").mkdir()
    (tmp_path / "proof_directory.md" / "proof_nested.md").touch()
    (tmp_path / "evidence_revisão.md").touch()
    (tmp_path / "evidence_directory.md").mkdir()
    manual_path = tmp_path / "manual-tests-evidences.md"
    if manual_file:
        manual_path.touch()
    else:
        manual_path.mkdir()
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), str(tmp_path)])

    evidence = runpy.run_path(str(SCRIPT), run_name="get-manual-evidence")
    evidence["main"]()

    expected = ["proof_fix.md", "evidence_revisão.md"]
    if manual_file:
        expected.append(manual_path.name)
    assert capsys.readouterr().out == json.dumps(expected, ensure_ascii=False) + "\n"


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
