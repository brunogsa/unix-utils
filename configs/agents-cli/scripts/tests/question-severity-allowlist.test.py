"""Guards that no review severity enum carries a QUESTION or
PERGUNTA value, so /pr-review posts no question finding.

Usage:
  ./run-tests.py <this file>
"""

import datetime
import subprocess
from pathlib import Path

import pytest

CLAUDE_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = Path(__file__).resolve().parents[4]
SEARCHED_TREES = ["skills", "internal-skills", "formats", "scripts", "lib/review"]
SEARCH_PATTERN = "QUESTION|PERGUNTA"

# Files whose QUESTION use is prose, not a severity value.
OPEN_QUESTION_MARKER_FILES = {
    "formats/spec/assets/spec-template.md",
    "formats/plan/assets/plan-template.md",
    "formats/plan/references/plan-writing.md",
    "skills/check-spec-and-plan/references/resolving-drift.md",
    "skills/check-spec-and-plan/references/self-review-checks.md",
    "skills/check-spec-and-plan/scripts/check-open-questions.py",
    "skills/check-spec-and-plan/scripts/tests/check-open-questions.test.py",
    "skills/task-status-markers/SKILL.md",
}
OTHER_PROSE_FILES = {
    "skills/improve-from-user/scripts/extract-session-feedback.py",
    "skills/improve-from-user/scripts/tests/extract-session-feedback.test.py",
    "scripts/review-verdict/tests/check-finding-bodies-layout.test.py",
}

# The AskUserQuestion tool name, not a severity.
TOOL_NAME_FILES = {"lib/review/scripts/review_runs.py"}
ALLOWED_FILES = (
    OPEN_QUESTION_MARKER_FILES | OTHER_PROSE_FILES | TOOL_NAME_FILES
)

REPO_PATH_PREFIX = "configs/agents-cli/"


def list_disallowed_hits(hit_files):
    return sorted(set(hit_files) - ALLOWED_FILES)


def _search_repo_hits():
    own_path = Path(__file__).resolve().relative_to(REPO_ROOT)
    own_exclusion = f":(exclude){own_path}"

    # This file names the pattern, so it excludes itself.
    result = subprocess.run(
        ["git", "grep", "-nE", SEARCH_PATTERN, "--"]
        + [f"{REPO_PATH_PREFIX}{tree}" for tree in SEARCHED_TREES]
        + [own_exclusion],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    hit_files = []
    for line in result.stdout.splitlines():
        path = line.split(":", 1)[0]
        hit_files.append(path.removeprefix(REPO_PATH_PREFIX))
    return hit_files


class TestSeverityEnumHoldsNoQuestion:
    def test_should_find_question_or_pergunta_only_in_an_allowlisted_file_so_pr_review_posts_no_question_finding(
        self,
    ):
        hit_files = _search_repo_hits()

        assert hit_files, "the search found nothing, so it is not reading the repo"
        assert list_disallowed_hits(hit_files) == []

    @pytest.mark.parametrize("path", [
        "scripts/get-fix-apply-list.py",
        "scripts/tests/get-fix-apply-list.test.py",
        "internal-skills/write-review-report/references/validator.md",
    ])
    def test_should_flag_any_file_outside_the_permanent_allowlist(self, path):
        assert list_disallowed_hits([path]) == [path]

    def test_should_keep_the_permanent_entries_allowed(self):
        assert list_disallowed_hits(ALLOWED_FILES) == []


@pytest.mark.parametrize("clock", ["2026-11-25", "2026-12-25", "2026-12-26"])
def test_fix_step_lists_the_judged_finding_even_with_a_retired_question_tag(tmp_path, monkeypatch, clock):
    class FixedDate(datetime.date):
        @classmethod
        def today(cls):
            return cls.fromisoformat(clock)

    verdict = tmp_path / "review_quality-gate_master.md"
    verdict.write_text(
        "## Findings\n\n"
        "### 9. [QUESTION][Recommended][auto-review] src/billing/tax.py\n\n"
        "### 10. [QUESTION][Recommended][test-sdd] Test tax rounding\n",
        encoding="utf-8",
    )
    scripts = CLAUDE_DIR / "scripts"
    monkeypatch.syspath_prepend(str(scripts / "tests"))
    monkeypatch.setattr(datetime, "date", FixedDate)
    from python_cli import run_python_cli

    result = run_python_cli(scripts / "get-fix-apply-list.py", verdict)

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["9"]
    assert result.stderr == ""
