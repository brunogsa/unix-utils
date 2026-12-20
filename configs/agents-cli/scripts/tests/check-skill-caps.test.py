"""Tests for the standards check, scripts/check-skill-caps.py.

The check reads each skill's and agent's caps through the
shared cap reader and exits non-zero when a declared cap
breaks its key's format. Fixtures are throwaway skill trees
under tmp_path; the live skills are never read.

Usage:
  ./run-tests.py <this file>
"""

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "check-skill-caps.py"


def write_skill(root, name, frontmatter_lines):
    skill_dir = root / name
    skill_dir.mkdir(parents=True)
    body = "\n".join(frontmatter_lines)
    path = skill_dir / "SKILL.md"
    path.write_text(f"---\nname: {name}\n{body}\n---\n\n# {name}\n")
    return path


def run_check(root):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
    )


def test_the_check_exits_non_zero_when_a_frontmatter_cap_breaks_its_keys_format(tmp_path):
    word_path = write_skill(tmp_path, "word-cap", ["cap-usd: eight"])
    write_skill(tmp_path, "thin-cents", ["cap-usd: 8.005"])
    write_skill(tmp_path, "fractional-minutes", [
        "cap-developer-minutes: 30.5",
        "cap-developer-minutes-runs: 10",
    ])
    write_skill(tmp_path, "good-cents", ["cap-usd: 8.01"])

    result = run_check(tmp_path)

    assert result.returncode == 1
    assert str(word_path) in result.stderr
    assert "cap-usd" in result.stderr
    assert "cap-developer-minutes" in result.stderr
    assert "good-cents" not in result.stderr


def test_the_check_exits_zero_when_every_declared_cap_is_valid(tmp_path):
    write_skill(tmp_path, "good-cents", ["cap-usd: 8.01"])
    write_skill(tmp_path, "no-cap", [])

    result = run_check(tmp_path)

    assert result.returncode == 0, result.stderr


def test_the_check_describes_itself_with_help():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert "--root" in result.stdout


def test_the_check_exits_non_zero_when_a_minutes_cap_and_its_runs_key_are_invalid_or_unpaired(tmp_path):
    zero_runs = write_skill(tmp_path, "zero-runs", [
        "cap-developer-minutes: 40",
        "cap-developer-minutes-runs: 0",
    ])
    no_runs = write_skill(tmp_path, "no-runs", ["cap-developer-minutes: 40"])
    no_cap = write_skill(tmp_path, "no-cap", ["cap-harness-minutes-runs: 10"])
    paired = write_skill(tmp_path, "paired", [
        "cap-harness-minutes: 20",
        "cap-harness-minutes-runs: 12",
    ])

    result = run_check(tmp_path)

    assert result.returncode == 1
    errors = result.stderr.splitlines()
    assert any(str(zero_runs) in line and "cap-developer-minutes-runs" in line for line in errors)
    assert any(str(no_runs) in line and "cap-developer-minutes-runs" in line for line in errors)
    assert any(str(no_cap) in line and "cap-harness-minutes" in line for line in errors)
    assert not any(str(paired) in line for line in errors)
