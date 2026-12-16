import json
import subprocess
from pathlib import Path


COMMAND = Path(__file__).resolve().parents[1] / "check-mermaid.py"


def test_extract_preserves_location_and_checks_unclosed_fences(tmp_path):
    document = tmp_path / "review notes.md"
    document.write_text("Summary\n\n```mermaid\nflowchart TD\nA --> B\n```\n\n```mermaid\n")
    result = subprocess.run([COMMAND, "--extract-before-edit", document], capture_output=True, text=True, check=True)
    assert json.loads(result.stdout) == [{"path": str(document), "line": 3, "source": "flowchart TD\nA --> B\n"}]

    result = subprocess.run([COMMAND, "--extract", document], capture_output=True, text=True)
    assert result.returncode == 2
    assert "unclosed Mermaid fence" in result.stderr
