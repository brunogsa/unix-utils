"""Tests for the shared cap reader, scripts/skill_caps.py.

The reader returns each skill's and agent's cap keys from its
frontmatter, so usage-audit, audit-session and the standards
check share one parser. Fixtures are throwaway skill trees under
tmp_path; the live skills are never read.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "skill_caps.py"


def load_reader():
    spec = importlib.util.spec_from_file_location("skill_caps", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_skill(root, name, frontmatter_lines):
    skill_dir = root / name
    skill_dir.mkdir(parents=True)
    body = "\n".join(frontmatter_lines)
    path = skill_dir / "SKILL.md"
    path.write_text(f"---\nname: {name}\n{body}\n---\n\n# {name}\n")
    return path


def test_usage_audit_gets_the_dollar_cap_from_the_skill_frontmatter(tmp_path):
    write_skill(tmp_path, "auto-review", ["cap-usd: 8"])
    write_skill(tmp_path, "brainstorm-why", ['description: "no cap here"'])
    reader = load_reader()

    caps = reader.collect_caps([tmp_path])

    assert caps["auto-review"]["caps"] == {"cap-usd": 8}
    assert 9.20 > caps["auto-review"]["caps"]["cap-usd"]
    assert caps["brainstorm-why"]["caps"] == {}


def test_audit_session_gets_the_dollar_cap_by_skill_name_from_the_command_line(tmp_path):
    write_skill(tmp_path, "pr-review", ["cap-usd: 8"])
    write_skill(tmp_path, "auto-review", ["cap-usd: 5"])

    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(tmp_path), "pr-review"],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {
        "pr-review": {
            "path": str(tmp_path / "pr-review" / "SKILL.md"),
            "caps": {"cap-usd": 8},
            "errors": [],
        }
    }
