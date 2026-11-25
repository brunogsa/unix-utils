"""Guards that no review severity enum carries a QUESTION or
PERGUNTA value, so /pr-review posts no question finding.

The check is a repo search, not a fixture: it runs
`git grep -nE 'QUESTION|PERGUNTA'` over the skills and scripts
trees and holds every hit to a closed allowlist of files whose
use is not a severity value.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import subprocess
from datetime import date
from pathlib import Path

CLAUDE_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = Path(__file__).resolve().parents[5]
SEARCHED_TREES = ["skills", "scripts"]
SEARCH_PATTERN = "QUESTION|PERGUNTA"

# Files whose QUESTION use is prose, not a severity value.
OPEN_QUESTION_MARKER_FILES = {
    "skills/spec-driven-development/assets/spec-template.md",
    "skills/spec-driven-development/assets/plan-template.md",
    "skills/spec-driven-development/references/plan-writing.md",
    "skills/spec-driven-development/references/resolving-drift.md",
    "skills/spec-driven-development/references/self-review-checks.md",
    "skills/spec-driven-development/scripts/check-open-questions.awk",
    "skills/spec-driven-development/scripts/check-open-questions.sh",
    "skills/spec-driven-development/scripts/tests/test-check-open-questions.sh",
    "skills/spec-driven-development/scripts/tests/test-plan-section.sh",
    "skills/plan-status-markers/SKILL.md",
}
OTHER_PROSE_FILES = {
    "skills/improve-from-user/scripts/extract-session-feedback.py",
    "skills/improve-from-user/scripts/tests/extract-session-feedback.test.py",
    "skills/code-review-pipeline/scripts/tests/check-finding-bodies-layout.test.py",
}

# The AskUserQuestion tool name, not a severity.
TOOL_NAME_FILES = {"skills/usage-audit/scripts/review_runs.py"}
ALLOWED_FILES = (
    OPEN_QUESTION_MARKER_FILES | OTHER_PROSE_FILES | TOOL_NAME_FILES
)

# Allowed only through the removal day of the legacy
# `[QUESTION]` heading exclusion, which is the day written in
# get-fix-apply-list.py.
DATED_FILES = {
    "scripts/get-fix-apply-list.py",
    "scripts/tests/get-fix-apply-list.test.py",
}
DATED_FILES_LAST_DAY = date(2026, 12, 25)

REPO_PATH_PREFIX = "configs/ai-docs/claude/"


def list_disallowed_hits(hit_files, today):
    """Hit files (paths under the claude dir) that are on no
    allowlist as of `today`."""
    allowed = set(ALLOWED_FILES)
    if today <= DATED_FILES_LAST_DAY:
        allowed |= DATED_FILES
    return sorted(set(hit_files) - allowed)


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


def _load_fix_apply_list_module():
    path = CLAUDE_DIR / "scripts" / "get-fix-apply-list.py"
    spec = importlib.util.spec_from_file_location("get_fix_apply_list", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestSeverityEnumHoldsNoQuestion:
    def test_should_make_every_copy_of_the_severity_enum_in_code_review_pipeline_and_quality_gate_alike_hold_only_important_recommended_and_nit_so_pr_review_posts_no_question_finding(
        self,
    ):
        hit_files = _search_repo_hits()

        assert hit_files, "the search found nothing, so it is not reading the repo"
        assert list_disallowed_hits(hit_files, date.today()) == []

    def test_should_flag_the_two_dated_files_the_day_after_the_removal_date(self):
        day_after = date(2026, 12, 26)

        flagged = list_disallowed_hits(sorted(DATED_FILES), day_after)

        assert flagged == sorted(DATED_FILES)

    def test_should_keep_the_two_dated_files_allowed_through_the_removal_date(self):
        flagged = list_disallowed_hits(sorted(DATED_FILES), DATED_FILES_LAST_DAY)

        assert flagged == []

    def test_should_flag_a_file_on_no_allowlist_even_before_the_removal_date(self):
        flagged = list_disallowed_hits(
            ["skills/code-review-pipeline/references/validator.md"],
            date(2026, 11, 25),
        )

        assert flagged == ["skills/code-review-pipeline/references/validator.md"]

    def test_should_pin_the_dated_allowlist_to_the_removal_date_written_inside_get_fix_apply_list(
        self,
    ):
        module = _load_fix_apply_list_module()

        assert module.LEGACY_QUESTION_LAST_DAY == DATED_FILES_LAST_DAY
