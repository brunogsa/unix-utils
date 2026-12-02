"""Unit tests for finding_bodies.parsing: the local verdict
heading with a farol. The dated read of the legacy heading
that has none is tested in check-finding-bodies-layout.test.py.

Usage:
  ./run-tests.py <this file>
"""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from finding_bodies.parsing import parse_findings

LEGACY_LAST_DAY = date(2026, 12, 25)
DAY_AFTER = date(2026, 12, 26)

FAROL_HEADINGS = [
    ("### 1. 🔴 [Important][refactor] `src/fees.py:42`", 1, ["Important", "refactor"]),
    ("### 3. [Done]🟡 [Recommended][refactor] `src/fees.py:42`", 3, ["Done", "Recommended", "refactor"]),
    ("### 2. 🔴 [Important][Pre-Existing][refactor] `src/fees.py:42`", 2, ["Important", "Pre-Existing", "refactor"]),
    ("### 4. 🟢 [Nit] `src/fees.py:42`", 4, ["Nit"]),
]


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
