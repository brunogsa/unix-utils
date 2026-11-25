"""Unit tests for finding_bodies.parsing: the local verdict
heading with a farol, and the dated read of the legacy heading
that has none.

Usage:
  ./run-tests.py <this file>
"""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from finding_bodies.checks import check_finding
from finding_bodies.parsing import parse_findings
from finding_bodies_support import make_body

LEGACY_LAST_DAY = date(2026, 12, 25)
DAY_AFTER = date(2026, 12, 26)

FAROL_HEADINGS = [
    ("### 1. 🔴 [Important][refactor] `src/fees.py:42`", 1, ["Important", "refactor"]),
    ("### 3. [Done]🟡 [Recommended][refactor] `src/fees.py:42`", 3, ["Done", "Recommended", "refactor"]),
    ("### 2. 🔴 [Important][Pre-Existing][refactor] `src/fees.py:42`", 2, ["Important", "Pre-Existing", "refactor"]),
    ("### 4. 🟢 [Nit] `src/fees.py:42`", 4, ["Nit"]),
]

LEGACY_HEADING = "### 5. [Important][refactor] `src/fees.py:42`"


def _parse_one(heading, today):
    findings, _ = parse_findings(f"## Findings\n\n{heading}\n\nbody\n", today=today)
    assert len(findings) == 1
    return findings[0]


class TestFarolHeading:
    @pytest.mark.parametrize("heading,number,tokens", FAROL_HEADINGS)
    def test_heading_with_a_farol_before_the_severity_tag_keeps_its_number_tags_and_path(
        self, heading, number, tokens,
    ):
        finding = _parse_one(heading, LEGACY_LAST_DAY)
        assert finding.number == number
        assert finding.heading_tokens == tokens
        assert finding.path == "src/fees.py"

    @pytest.mark.parametrize("heading,number,tokens", FAROL_HEADINGS)
    def test_heading_with_a_farol_is_still_read_the_day_after_the_legacy_day(
        self, heading, number, tokens,
    ):
        finding = _parse_one(heading, DAY_AFTER)
        assert finding.heading_tokens == tokens
        assert not finding.is_expired_legacy_heading


class TestLegacyHeadingWithoutFarol:
    def test_heading_without_a_farol_is_read_on_the_last_legacy_day(self):
        finding = _parse_one(LEGACY_HEADING, LEGACY_LAST_DAY)
        assert finding.heading_tokens == ["Important", "refactor"]
        assert not finding.is_expired_legacy_heading

    def test_heading_without_a_farol_is_flagged_expired_the_day_after_the_last_legacy_day(self):
        finding = _parse_one(LEGACY_HEADING, DAY_AFTER)
        assert finding.heading_tokens == ["Important", "refactor"]
        assert finding.is_expired_legacy_heading

    def test_checker_reports_an_expired_legacy_heading_as_missing_its_farol(self):
        finding = _parse_one(LEGACY_HEADING, DAY_AFTER)
        finding.lines = [(line, False) for line in make_body().splitlines()]
        reasons = check_finding(finding)
        assert len(reasons) == 1
        assert "farol" in reasons[0] and "2026-12-25" in reasons[0]
