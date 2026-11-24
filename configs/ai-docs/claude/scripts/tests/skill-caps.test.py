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
    assert spec is not None and spec.loader is not None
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


def test_never_reads_a_skill_md_inside_a_gitignored_folder_under_skills(tmp_path):
    write_skill(tmp_path, "auto-review", ["cap-usd: 8"])
    write_skill(tmp_path, "ignored-skill", ["cap-usd: 3"])
    (tmp_path / ".gitignore").write_text("ignored-skill/\n")
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    reader = load_reader()

    caps = reader.collect_caps([tmp_path])

    assert list(caps) == ["auto-review"]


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


def test_a_cap_in_the_wrong_format_is_reported_with_its_path_and_key_while_other_skills_still_read(tmp_path):
    word_path = write_skill(tmp_path, "word-cap", ["cap-usd: eight"])
    sign_path = write_skill(tmp_path, "sign-cap", ["cap-usd: $8"])
    write_skill(tmp_path, "fractional-minutes", ["cap-developer-minutes: 30.5"])
    write_skill(tmp_path, "thin-cents", ["cap-usd: 8.005"])
    write_skill(tmp_path, "good-cents", ["cap-usd: 8.01"])
    reader = load_reader()

    caps = reader.collect_caps([tmp_path])

    assert len(caps["word-cap"]["errors"]) == 1
    assert str(word_path) in caps["word-cap"]["errors"][0]
    assert "cap-usd" in caps["word-cap"]["errors"][0]
    assert str(sign_path) in caps["sign-cap"]["errors"][0]
    assert "cap-developer-minutes" in caps["fractional-minutes"]["errors"][0]
    assert "cap-usd" in caps["thin-cents"]["errors"][0]
    assert caps["word-cap"]["caps"] == {}
    assert caps["good-cents"]["errors"] == []
    assert caps["good-cents"]["caps"] == {"cap-usd": 8.01}


def test_the_command_line_prints_a_bad_caps_error_and_still_prints_the_other_skills(tmp_path):
    bad_path = write_skill(tmp_path, "word-cap", ["cap-usd: eight"])
    write_skill(tmp_path, "auto-review", ["cap-usd: 8"])

    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(tmp_path)],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["auto-review"]["caps"] == {"cap-usd": 8}
    assert str(bad_path) in result.stderr
    assert "cap-usd" in result.stderr


def test_a_paired_minutes_cap_is_read_with_its_runs_count(tmp_path):
    write_skill(
        tmp_path,
        "paired",
        ["cap-harness-minutes: 20", "cap-harness-minutes-runs: 12"],
    )
    reader = load_reader()

    caps = reader.collect_caps([tmp_path])

    assert caps["paired"]["caps"] == {
        "cap-harness-minutes": 20,
        "cap-harness-minutes-runs": 12,
    }


def test_the_command_line_exits_2_naming_a_skill_that_does_not_exist(tmp_path):
    write_skill(tmp_path, "pr-review", ["cap-usd: 8"])

    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(tmp_path), "no-such-skill"],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 2
    assert "unknown skill or agent: no-such-skill" in result.stderr
    assert result.stdout == ""


def test_a_zero_or_negative_cap_is_reported_invalid_and_compared_against_nothing(tmp_path):
    zero_dollars = write_skill(tmp_path, "zero-dollars", ["cap-usd: 0"])
    negative_dollars = write_skill(tmp_path, "negative-dollars", ["cap-usd: -1"])
    zero_minutes = write_skill(
        tmp_path,
        "zero-minutes",
        ["cap-harness-minutes: 0", "cap-harness-minutes-runs: 10"],
    )
    reader = load_reader()

    caps = reader.collect_caps([tmp_path])

    assert str(zero_dollars) in caps["zero-dollars"]["errors"][0]
    assert "cap-usd" in caps["zero-dollars"]["errors"][0]
    assert str(negative_dollars) in caps["negative-dollars"]["errors"][0]
    assert str(zero_minutes) in caps["zero-minutes"]["errors"][0]
    assert "cap-harness-minutes" in caps["zero-minutes"]["errors"][0]
    for name in ("zero-dollars", "negative-dollars", "zero-minutes"):
        assert caps[name]["caps"] == {}
