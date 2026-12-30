import subprocess
import sys
from pathlib import Path

import pytest

from python_cli import run_python_cli

CHECK = Path(__file__).resolve().parents[1] / "check-skill-authoring.py"
PAIR = "- [Instruction] Do it.\n  - [Why] It matters.\n"


def skill(root, name="demo", body="Read this.", fields=""):
    directory = root / name
    directory.mkdir()
    budget = "instructions-budget: 1\n" if name.endswith("-standards") else ""
    entry = directory / "SKILL.md"
    entry.write_text(f"---\nname: {name}\ndescription: Check this.\n{budget}{fields}---\n{body}")
    return entry


def test_personal_skills():
    result = subprocess.run([sys.executable, str(CHECK), str(CHECK.parents[1] / "skills")],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr


def test_rules_and_literal_examples(tmp_path):
    skill(tmp_path, "demo-standards", PAIR)
    skill(tmp_path, body=f"~~~md\n{PAIR}~~~\nUse `[Instruction]`.")
    (tmp_path / "synced").mkdir()
    assert run_python_cli(CHECK, tmp_path).returncode == 0


@pytest.mark.parametrize("body", [
    "", "- [Instruction] Missing reason", "  - [Why] Orphan", PAIR.replace("  -", "-"),
])
def test_requires_complete_pairs(tmp_path, body):
    skill(tmp_path, "demo-standards", body)
    assert run_python_cli(CHECK, tmp_path).returncode == 1


def test_reports_all_misplaced_markers(tmp_path):
    skill(tmp_path, body="> - [Instruction] Ordinary skill")
    entry = skill(tmp_path, "demo-standards", PAIR)
    for folder in ("assets", "references"):
        path = entry.parent / folder / "extra.md"
        path.parent.mkdir()
        path.write_text(PAIR)
    result = run_python_cli(CHECK, tmp_path)
    assert result.returncode == 1
    for path in ("demo/SKILL.md", "assets/extra.md", "references/extra.md"):
        assert path in result.stderr


def test_rejects_budget_on_ordinary_skills(tmp_path):
    skill(tmp_path, fields="instructions-budget : 2\n")
    assert "instructions-budget" in run_python_cli(CHECK, tmp_path).stderr


@pytest.mark.parametrize("fields", [
    "words-budget: 4097", "words-budget: off", "extra: value",
    "description: repeated", "disable-model-invocation: yes",
    'user-invocable: "true"', "compatibility: []", "cap-usd: 1.111",
    "cap-harness-minutes: 2", "cap-developer-minutes-runs: 2",
    "instructions-budget: 2", "cap-unknown: 42", "cap-usd : -2",
    "user-invocable: !!str false", "cap-harness-minutes : 20",
])
def test_invalid_fields(tmp_path, fields):
    skill(tmp_path, fields=fields + "\n")
    result = run_python_cli(CHECK, tmp_path)
    assert result.returncode == 1
    assert fields.split(":")[0].strip() in result.stderr


@pytest.mark.parametrize("header", [
    "name: demo", "description: Hello", "name: other\ndescription: Hi",
    "name: demo\ndescription: [", "name: demo\ndescription: ' '",
    "name: demo\ndescription: >-\n  " + "a" * 249 + "\n  b",
])
def test_bad_headers(tmp_path, header):
    skill(tmp_path).write_text(f"---\n{header}\n---\n")
    assert run_python_cli(CHECK, tmp_path).returncode == 1


def test_implement_can_declare_an_8192_word_budget(tmp_path):
    skill(tmp_path, "implement", fields="words-budget: 8192\n")

    result = run_python_cli(CHECK, tmp_path)

    assert result.returncode == 0, result.stderr


def test_implement_declaring_8193_words_reports_the_8192_ceiling(tmp_path):
    skill(tmp_path, "implement", fields="words-budget: 8193\n")

    result = run_python_cli(CHECK, tmp_path)

    assert "words-budget exceeds 8192" in result.stderr
    assert result.returncode == 1


def test_limits_and_paired_caps(tmp_path):
    skill(tmp_path, "a" * 64, fields=(
        "words-budget: 4096\nuser-invocable: false\ndisable-model-invocation: true\n"
        "cap-harness-minutes: 22\ncap-harness-minutes-runs: 4\ncap-usd: 0.01\n"
    ))
    entry = skill(tmp_path)
    entry.write_text(entry.read_text().replace("Check this.", "a" * 250))
    assert run_python_cli(CHECK, tmp_path).returncode == 0


def test_missing_budget_and_long_name(tmp_path):
    entry = skill(tmp_path, "demo-standards", PAIR)
    entry.write_text(entry.read_text().replace("instructions-budget: 1\n", ""))
    skill(tmp_path, "x" * 65)
    result = run_python_cli(CHECK, tmp_path)
    assert "missing instructions-budget" in result.stderr
    assert "64 characters" in result.stderr
