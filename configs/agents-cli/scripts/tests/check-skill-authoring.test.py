import subprocess
import sys
from pathlib import Path

import pytest

CHECK = Path(__file__).resolve().parents[1] / "check-skill-authoring.py"
PAIR = "- [Instruction] Do it.\n  - [Why] It matters.\n"


def run(root):
    return subprocess.run([sys.executable, str(CHECK), str(root)],
                          capture_output=True, text=True, check=False)


def skill(root, name="demo", body="Read this.", fields=""):
    directory = root / name
    directory.mkdir()
    budget = "instructions-budget: 1\n" if name.endswith("-standards") else ""
    entry = directory / "SKILL.md"
    entry.write_text(f"---\nname: {name}\ndescription: Check this.\n{budget}{fields}---\n{body}")
    return entry


def test_personal_skills():
    result = run(CHECK.parents[1] / "skills")
    assert result.returncode == 0, result.stderr


def test_rules_and_literal_examples(tmp_path):
    skill(tmp_path, "demo-standards", PAIR)
    skill(tmp_path, body=f"~~~md\n{PAIR}~~~\nUse `[Instruction]`.")
    (tmp_path / "synced").mkdir()
    assert run(tmp_path).returncode == 0


@pytest.mark.parametrize("body", [
    "", "- [Instruction] Missing reason", "  - [Why] Orphan", PAIR.replace("  -", "-"),
])
def test_requires_complete_pairs(tmp_path, body):
    skill(tmp_path, "demo-standards", body)
    assert run(tmp_path).returncode == 1


def test_reports_all_misplaced_markers(tmp_path):
    skill(tmp_path, body="> - [Instruction] Ordinary skill")
    entry = skill(tmp_path, "demo-standards", PAIR)
    for folder in ("assets", "references"):
        path = entry.parent / folder / "extra.md"
        path.parent.mkdir()
        path.write_text(PAIR)
    result = run(tmp_path)
    assert result.returncode == 1
    for path in ("demo/SKILL.md", "assets/extra.md", "references/extra.md"):
        assert path in result.stderr


def test_rejects_budget_on_ordinary_skills(tmp_path):
    skill(tmp_path, fields="instructions-budget : 2\n")
    assert "instructions-budget" in run(tmp_path).stderr
