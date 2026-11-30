"""Guards that no tracked file under configs/ai-docs/agents-cli
writes a review severity tag outside the farol form, outside
a closed allowlist.

The farol form is a colored circle before the severity tag:
`### 1. 🔴 [Important][refactor] <path>` for a local heading
and `**🔴 [Important]**` for a body tag line. The old form
has no circle. The check is a repo search, not a fixture: it
reads every tracked file and holds each old-form hit to the
allowlist below.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import re
import subprocess
from datetime import date
from pathlib import Path

import pytest

CLAUDE_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = Path(__file__).resolve().parents[5]
REPO_PATH_PREFIX = "configs/ai-docs/agents-cli/"

SEVERITY_WORDS = r"Important|Recommended|Nit|Pre"
SEVERITY_PLACEHOLDERS = r"<?SEV(?:ERITY)?>?|\{severity\}"

# A numbered, `N` or `{...}` local heading whose severity tag
# has no farol before it, after an optional `[Done]` or
# `[AI!...]` mark. A placeholder severity counts as a tag.
OLD_HEADING = (
    r"### (?:\d+|N|\{[^}]+\})\. "
    r"(?:\[(?:Done|AI![^\]]*)\])?"
    rf"\[(?:{SEVERITY_WORDS}|{SEVERITY_PLACEHOLDERS})"
)

# A body tag line in capitals or in Portuguese, or built from a
# format field, as in `**[{tag}]**`.
OLD_BODY_TAG_LINE = (
    r"\*\*\[(?:IMPORTANT|RECOMMENDED|NIT|IMPORTANTE|RECOMENDADO"
    r"|\{[^}]+\})\]\*\*"
)
OLD_BARE_BODY_TAG = r"\[(?:IMPORTANT|RECOMMENDED)\]"

# A placeholder severity tag, wherever it is written.
OLD_PLACEHOLDER = r"\[<?SEV(?:ERITY)?>?\]|<SEV(?:ERITY)?>"

# A test `prefix=` value that opens with a bare severity tag.
OLD_PREFIX_VALUE = r"prefix=f?\"\[(?:Important|Recommended|Nit|\{[^}]+\})"

OLD_FORM_PATTERN = re.compile(
    "|".join(
        [
            OLD_HEADING,
            OLD_BODY_TAG_LINE,
            OLD_BARE_BODY_TAG,
            OLD_PLACEHOLDER,
            OLD_PREFIX_VALUE,
        ]
    )
)

# A minified line is skipped, so one pathological line cannot
# stall the search.
MAX_SEARCHED_LINE_LENGTH = 2000

# Files that keep the old form on purpose. This is the closed
# list; adding an entry is a spec change.
#
# - get-fix-apply-list.test.py: fixtures pinning the legacy
#   read of get-fix-apply-list.py, a heading reader that reads
#   both forms with no farol window.
#
# - check-finding-bodies-layout.test.py: the rejected body tag
#   forms and the legacy heading read of the finding-body
#   checker.
#
# - checks.py: its error message names a rejected form to
#   report its rejection.
#
# - check-finding-bodies-citations-and-cli.test.py: no-farol
#   `prefix=` values that build its failing CLI verdicts.
#
# Each of these is a spec-listed exception, not a default.
PERMANENT_ALLOWED_FILES = {
    "scripts/tests/get-fix-apply-list.test.py",
    "skills/code-review-pipeline/scripts/tests/check-finding-bodies-layout.test.py",
    "skills/code-review-pipeline/scripts/finding_bodies/checks.py",
    "skills/code-review-pipeline/scripts/tests/check-finding-bodies-citations-and-cli.test.py",
}

# Allowed only through the removal day of the dated legacy
# read of the heading without a farol, which is the day
# written in get-test-sdd-dispatch-list.py.
DATED_ALLOWED_FILES = {"scripts/tests/get-test-sdd-dispatch-list.test.py"}
DATED_FILES_LAST_DAY = date(2026, 12, 25)


def list_allowed_files(today):
    allowed = set(PERMANENT_ALLOWED_FILES)
    if today <= DATED_FILES_LAST_DAY:
        allowed |= DATED_ALLOWED_FILES
    return allowed


def list_disallowed_hits(hit_files, today):
    """Hit files (paths under the claude dir) that are on no
    allowlist as of `today`."""
    return sorted(set(hit_files) - list_allowed_files(today))


def has_old_form(line):
    return OLD_FORM_PATTERN.search(line) is not None


def _list_tracked_files():
    result = subprocess.run(
        ["git", "ls-files", "-z", "--", REPO_PATH_PREFIX],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [path for path in result.stdout.split("\0") if path]


def _search_repo_hits():
    own_path = str(Path(__file__).resolve().relative_to(REPO_ROOT))
    hit_files = set()

    # This file names every pattern, so it excludes itself.
    for path in _list_tracked_files():
        if path == own_path:
            continue
        try:
            text = (REPO_ROOT / path).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        for line in text.splitlines():
            if len(line) <= MAX_SEARCHED_LINE_LENGTH and has_old_form(line):
                hit_files.add(path.removeprefix(REPO_PATH_PREFIX))
                break
    return hit_files


def _load_test_sdd_dispatch_list_module():
    path = CLAUDE_DIR / "scripts" / "get-test-sdd-dispatch-list.py"
    spec = importlib.util.spec_from_file_location("get_test_sdd_dispatch_list", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


OLD_FORM_LINES = [
    "### 1. [Important][refactor] `src/fees.py:42`",
    "### 3. [Done][Recommended][refactor] Split the parser",
    "### 3. [AI!][Nit] Rename the helper",
    "### 1. [AI!: use helper X][Recommended][refactor] Foo",
    "### N. [SEVERITY][metrics] <title>",
    "### N. [SEV][auto-review|refactor] <title>",
    "### N. [Done][<SEV>][metrics] <title>",
    "### {number}. [{severity}][metrics] Split the long test body",
    "**[RECOMMENDED]**",
    "**[IMPORTANTE]**",
    '    return f"**[{tag}]**"',
    "- [IMPORTANT] Line 42: Validate userId before query",
    "`[SEVERITY]` is the finding's ordinal rank",
    "a heading of the shape `<SEV>`",
    'finding = make_finding(prefix="[Nit]")',
    'finding = make_finding(prefix=f"[{severity}]", body=body)',
]

FAROL_LINES = [
    "### 1. 🔴 [Important][refactor] `src/fees.py:42`",
    "### 3. [Done]🟡 [Recommended][refactor] Split the parser",
    "### 3. [AI!]🟢 [Nit] Rename the helper",
    "### 1. [AI!: use helper X]🟡 [Recommended][refactor] Foo",
    "### 2. 🔴 [Important][Pre-Existing][refactor] `src/fees.py:42`",
    "**🔴 [Important]**",
    "**🟡 [Recommended] [Pre-Existing]**",
    'finding = make_finding(prefix="🟡 [Recommended]")',
    "Tag a heading `[AI!]` to select a finding.",
]


class TestOldSeverityTagSearch:
    @pytest.mark.parametrize("line", OLD_FORM_LINES)
    def test_should_flag_a_severity_tag_written_without_its_farol(self, line):
        assert has_old_form(line)

    @pytest.mark.parametrize("line", FAROL_LINES)
    def test_should_leave_a_severity_tag_written_with_its_farol_alone(self, line):
        assert not has_old_form(line)


class TestNoSeverityTagOutsideTheFarolForm:
    def test_should_find_every_old_form_tag_in_the_claude_config_only_in_an_allowlisted_file(
        self,
    ):
        hit_files = _search_repo_hits()

        assert hit_files, "the search found nothing, so it is not reading the repo"
        assert list_disallowed_hits(hit_files, date.today()) == []


class TestDatedAllowlistEntry:
    def test_should_flag_the_dated_file_the_day_after_the_removal_date(self):
        flagged = list_disallowed_hits(sorted(DATED_ALLOWED_FILES), date(2026, 12, 26))

        assert flagged == sorted(DATED_ALLOWED_FILES)

    def test_should_keep_the_dated_file_allowed_through_the_removal_date(self):
        flagged = list_disallowed_hits(sorted(DATED_ALLOWED_FILES), DATED_FILES_LAST_DAY)

        assert flagged == []

    def test_should_flag_a_file_on_no_allowlist_even_before_the_removal_date(self):
        flagged = list_disallowed_hits(
            ["skills/implement/scripts/split-forced-refactors.py"],
            date(2026, 11, 25),
        )

        assert flagged == ["skills/implement/scripts/split-forced-refactors.py"]

    def test_should_keep_the_permanent_entries_allowed_after_the_removal_date(self):
        flagged = list_disallowed_hits(sorted(PERMANENT_ALLOWED_FILES), date(2027, 6, 1))

        assert flagged == []

    def test_should_pin_the_dated_allowlist_to_the_removal_date_written_inside_the_dispatch_list_parser(
        self,
    ):
        module = _load_test_sdd_dispatch_list_module()

        assert module.LEGACY_HEADING_LAST_DAY == DATED_FILES_LAST_DAY
