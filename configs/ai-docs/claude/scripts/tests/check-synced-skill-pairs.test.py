"""Tests for scripts/check-synced-skill-pairs.py.

The check groups every synced SKILL.md by its frontmatter name.
Fixtures are throwaway bucket trees under tmp_path; the real
synced skills are never read.

Usage:
  ./run-tests.py <this file>
"""

import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "check-synced-skill-pairs.py"

PDF_SKILL = "---\nname: pdf\ndescription: Read and write PDF files.\n---\n\n# pdf\n"


def write_synced_skill(root, bucket, folder, content):
    skill_dir = root / bucket / folder
    skill_dir.mkdir(parents=True)
    path = skill_dir / "SKILL.md"
    path.write_text(content)
    return path


def run_check(root):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--root", str(root)],
        capture_output=True,
        text=True,
    )


def test_a_root_folder_that_does_not_exist_fails_naming_it(tmp_path):
    missing_root = tmp_path / "never-synced"

    result = run_check(missing_root)

    assert result.returncode == 1
    assert str(missing_root) in result.stderr
    assert result.stdout == ""


def test_a_same_name_pair_with_identical_content_is_listed_once_with_no_message(tmp_path):
    write_synced_skill(tmp_path, "bucket-a", "pdf", PDF_SKILL)
    write_synced_skill(tmp_path, "bucket-b", "pdf", PDF_SKILL)

    result = run_check(tmp_path)

    assert result.returncode == 0
    assert result.stdout.splitlines() == ["pdf"]
    assert result.stderr == ""


def test_a_same_name_pair_whose_content_differs_fails_naming_both_files(tmp_path):
    first = write_synced_skill(tmp_path, "bucket-a", "pdf", PDF_SKILL)
    second = write_synced_skill(
        tmp_path,
        "bucket-b",
        "pdf",
        PDF_SKILL.replace("Read and write", "Merge and split"),
    )

    result = run_check(tmp_path)

    assert result.returncode == 1
    assert str(first) in result.stderr
    assert str(second) in result.stderr


def test_a_synced_skill_with_no_frontmatter_name_fails_naming_its_file(tmp_path):
    nameless = write_synced_skill(
        tmp_path,
        "bucket-a",
        "orphan",
        "---\ndescription: Has no name.\n---\n\n# orphan\n",
    )

    result = run_check(tmp_path)

    assert result.returncode == 1
    assert str(nameless) in result.stderr
