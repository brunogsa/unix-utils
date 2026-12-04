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


REVIEWED_SHA = "3f9c2a7e1b4d6058c9e2f7a1d3b5c8e0f2a4b6d8"
FIX_SHA = "8d1e4b7a0c3f6e9b2d5a8c1f4e7b0a3d6c9f2e5b"
MERGED_HEADING = "### 7. 🔴 [Important][auto-review] Fees billed 100x too high"


def _parse_body(body):
    findings, _ = parse_findings(f"## Findings\n\n{MERGED_HEADING}\n\n{body}\n", today=LEGACY_LAST_DAY)
    assert len(findings) == 1
    return findings[0]


def _fields(anchor):
    return (anchor.sha, anchor.path, anchor.start, anchor.end, anchor.side)


class TestLocationAnchors:
    def test_anchor_line_under_the_heading_gives_the_reviewed_commit_path_line_range_and_side(self):
        finding = _parse_body(f"**Anchor**: {REVIEWED_SHA} src/billing/fees.ts:42-48 RIGHT\n\n**🔴 [Important]**")
        assert _fields(finding.anchor) == (REVIEWED_SHA, "src/billing/fees.ts", 42, 48, "RIGHT")

    def test_fix_anchor_line_beside_the_applied_outcome_gives_the_fix_commit_and_changed_lines(self):
        finding = _parse_body(
            f"**🔴 [Important]**\n\nAPPLIED ({FIX_SHA[:8]})\n\n"
            f"**Fix anchor**: {FIX_SHA} src/billing/fees.ts:43-44 RIGHT"
        )
        assert _fields(finding.fix_anchor) == (FIX_SHA, "src/billing/fees.ts", 43, 44, "RIGHT")

    def test_path_holding_a_colon_keeps_the_colon_in_the_anchored_path(self):
        finding = _parse_body(f"**Anchor**: {REVIEWED_SHA} docs/notes:draft.md:3-3 LEFT")
        assert _fields(finding.anchor) == (REVIEWED_SHA, "docs/notes:draft.md", 3, 3, "LEFT")

    def test_finding_with_no_anchor_lines_has_neither_anchor(self):
        finding = _parse_body("**🔴 [Important]**\n\nFees come out 100x too high.")
        assert finding.anchor is None
        assert finding.fix_anchor is None

    def test_anchor_line_quoted_inside_a_code_block_is_not_the_findings_anchor(self):
        finding = _parse_body(f"```markdown\n**Anchor**: {REVIEWED_SHA} src/fees.ts:1-2 RIGHT\n```")
        assert finding.anchor is None

    def test_anchor_line_off_the_documented_shape_keeps_its_text_and_reads_no_fields(self):
        finding = _parse_body("**Anchor**: src/billing/fees.ts line 42")
        assert finding.anchor.text == "src/billing/fees.ts line 42"
        assert _fields(finding.anchor) == (None, None, None, None, None)
