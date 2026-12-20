"""Blackbox CLI tests for check-finding-bodies.py: the layout
of a finding body (severity tag, heading ordinal, suggestion
and trade-off sections).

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
from finding_bodies_support import (
    EN_SUGGESTION,
    EN_TRADEOFF,
    NIT_PREFIX,
    PT_NIT_PREFIX,
    PT_SUGGESTION,
    PT_TRADEOFF,
    REVIEWED_SHA,
    SUGGESTION_TEXT,
    SUMMARY,
    TRADEOFF_TEXT,
    anchor_line,
    assert_passes,
    check_findings_json,
    check_script,
    check_text,
    make_body,
    make_finding,
    make_json_finding,
    make_verdict,
    run_script,
    violations_of,
    write_file,
    write_json_file,
)

SEVERITIES = ["Important", "Recommended", "Nit"]

ALLOWED_TAGS_MESSAGE = "**🔴 [Important]**, **🟡 [Recommended]** or **🟢 [Nit]**"

REJECTED_TAG_LINES = [
    "**[IMPORTANTE]**",
    "**[IMPORTANT]**",
    "**[RECOMMENDED]**",
    "**[RECOMENDADO]**",
    "**[NIT]**",
    "**[QUESTION]**",
    "**[PERGUNTA]**",
    "**🔴 [IMPORTANT]**",
    "**🔴️ [Important]**",
    "**🔵 [Important]**",
    "**🟡 [Important]**",
    "**🔴 [Important] [Pre-existing]**",
    "**🔴 [Important][Pre-Existing]**",
    "**🔴[Important]**",
]

RETIRED_TAG_ORDINALS = [
    ("MANDATORY", "Important"),
    ("OBRIGATÓRIO", "Important"),
    ("NITPICK", "Nit"),
    ("OPTIONAL", "Nit"),
    ("OPCIONAL", "Nit"),
]



class TestWellFormedFindings:
    def test_english_finding_with_all_sections_passes(self, tmp_path):
        assert_passes(check_text(tmp_path, make_verdict(make_finding())))

    def test_portuguese_finding_with_all_sections_passes(self, tmp_path):
        body = make_body(suggestion_label=PT_SUGGESTION, tradeoff_label=PT_TRADEOFF)
        assert_passes(check_text(tmp_path, make_verdict(make_finding(body=body))))

    def test_verdict_whose_findings_section_says_none_passes(self, tmp_path):
        assert_passes(check_text(tmp_path, "# Review\n\n## Findings\n\nNone.\n"))

    @pytest.mark.parametrize("severity", SEVERITIES)
    @pytest.mark.parametrize("is_pre_existing", [False, True])
    def test_each_farol_tag_line_passes_under_its_matching_heading_ordinal(
        self, tmp_path, severity, is_pre_existing,
    ):
        before_tag = NIT_PREFIX if severity == "Nit" else None
        body = make_body(tag=severity, is_pre_existing=is_pre_existing, before_tag=before_tag)
        finding = make_finding(prefix=f"[{severity}]", body=body)
        assert_passes(check_text(tmp_path, make_verdict(finding)))

    def test_local_heading_with_a_farol_before_the_severity_tag_and_other_tags_in_place_passes(
        self, tmp_path,
    ):
        done = make_finding(number=3, prefix="[Done]🟡 [Recommended][refactor]", body=make_body(tag="Recommended"))
        pre_existing = make_finding(
            number=2, prefix="🔴 [Important][Pre-Existing][refactor]",
            body=make_body(is_pre_existing=True),
        )
        assert_passes(check_text(tmp_path, make_verdict(done, pre_existing)))

    @pytest.mark.parametrize("tag_line", REJECTED_TAG_LINES)
    def test_tag_line_off_the_six_pinned_farol_forms_is_flagged_naming_the_pinned_forms(
        self, tmp_path, tag_line,
    ):
        finding = make_finding(body=make_body(raw_tag_line=tag_line))
        lines = violations_of(check_text(tmp_path, make_verdict(finding)))
        assert any(ALLOWED_TAGS_MESSAGE in line for line in lines)


class TestFindingProse:
    @pytest.mark.parametrize("input_kind", ["verdict", "routed JSON"])
    def test_should_flag_wrapped_finding_prose_with_its_body_line(self, tmp_path, input_kind):
        body = make_body(summary="The fee is wrong because the rate is applied\nas a whole number.")
        result = self.check_body(tmp_path, input_kind, body)

        assert violations_of(result)[0].endswith("hard-wrap on body line 4 (continues-prose)")

    @pytest.mark.parametrize("input_kind", ["verdict", "routed JSON"])
    def test_should_allow_intentional_breaks_quotes_and_fenced_examples(self, tmp_path, input_kind):
        body = make_body(summary=(
            "First rendered line.  \n"
            "Second rendered line.\n\n"
            "> Original comment used\n"
            "> a wrapped quotation.\n\n"
            "~~~~markdown\n"
            "### 2. Literal heading in a sample\n"
            "This line wraps inside the\n"
            "example.\n"
            "~~~~"
        ))

        assert_passes(self.check_body(tmp_path, input_kind, body))

    def test_should_check_planned_test_prose_without_applying_review_layout(self, tmp_path):
        body = "- The nearest test accepts a missing CNPJ and therefore does not\n  cover registration."
        finding = make_finding(prefix="🟡 [Recommended][test-sdd]", body=body)

        assert "continues-bullet" in violations_of(check_text(tmp_path, make_verdict(finding)))[0]

    def test_should_check_posted_thread_summary_without_requiring_standard_finding_layout(self, tmp_path):
        finding = (
            "### 1. [auto-review] Fee conversion\n\n"
            "> The original reviewer\n"
            "> chose to wrap this sentence.\n\n"
            "The reply confirms that the rate\n"
            "is stored as an integer percentage.\n"
        )
        verdict = write_file(tmp_path, make_verdict(finding))

        assert len(violations_of(run_script("--format-only", verdict))) == 1
        assert_passes(run_script(
            "--format-only", write_file(tmp_path, finding.replace("rate\nis", "rate is")),
        ))

    @pytest.mark.parametrize("input_kind", ["verdict", "routed JSON"])
    def test_should_flag_a_long_single_line_json_example_in_a_finding(self, tmp_path, input_kind):
        record = '{"requestId":"' + "a" * 128 + '"}'
        body = make_body(suggestion_text=f"```json\n{record}\n```")

        assert "JSON code blocks" in violations_of(self.check_body(tmp_path, input_kind, body))[0]

    @staticmethod
    def check_body(tmp_path, input_kind, body):
        if input_kind == "routed JSON":
            return check_findings_json(write_json_file(tmp_path, [make_json_finding(body=body)]))
        return check_text(tmp_path, make_verdict(make_finding(body=body)))


class TestSeverityTagLine:
    def test_finding_opening_with_prose_before_the_tag_is_flagged(self, tmp_path):
        body = make_body(before_tag="**CONFIRMED.** The rate is applied twice.")
        path = write_file(tmp_path, make_verdict(make_finding(body=body)))
        lines = violations_of(check_script(path))
        assert len(lines) == 1
        assert lines[0].startswith(f"{path}: finding 1: ")
        assert "severity tag" in lines[0]

    def test_tag_outside_the_allowed_set_is_flagged(self, tmp_path):
        body = make_body(raw_tag_line="**[CRITICAL]**")
        path = write_file(tmp_path, make_verdict(make_finding(body=body)))
        lines = violations_of(check_script(path))
        assert any(
            line.startswith(f"{path}: finding 1: ") and "severity tag" in line
            for line in lines
        )

    def test_tag_without_bold_markup_is_flagged(self, tmp_path):
        body = make_body().replace("**🔴 [Important]**", "🔴 [Important]")
        lines = violations_of(check_text(tmp_path, make_verdict(make_finding(body=body))))
        assert any("severity tag" in line for line in lines)

    @pytest.mark.parametrize("tag,ordinal", RETIRED_TAG_ORDINALS)
    def test_retired_tag_is_flagged_naming_every_allowed_tag(self, tmp_path, tag, ordinal):
        body = make_body(raw_tag_line=f"**[{tag}]**")
        finding = make_finding(prefix=f"[{ordinal}]", body=body)
        lines = violations_of(check_text(tmp_path, make_verdict(finding)))
        assert len(lines) == 1
        assert ALLOWED_TAGS_MESSAGE in lines[0]


class TestHeadingOrdinal:
    def test_ordinal_contradicting_the_tag_is_flagged(self, tmp_path):
        path = write_file(tmp_path, make_verdict(make_finding(prefix="[Recommended]")))
        lines = violations_of(check_script(path))
        assert len(lines) == 1
        assert lines[0].startswith(f"{path}: finding 1: ")
        assert "[Recommended]" in lines[0] and "[Important]" in lines[0]

    def test_heading_with_no_ordinal_is_flagged(self, tmp_path):
        text = make_verdict(make_finding(prefix="[Done]🔴 "))
        lines = violations_of(check_text(tmp_path, text))
        assert len(lines) == 1
        assert "ordinal" in lines[0]

    @pytest.mark.parametrize("legacy_ordinal,ordinal", [
        ("HIGH", "Important"),
        ("MEDIUM", "Recommended"),
        ("LOW", "Nit"),
    ])
    def test_heading_still_on_the_retired_high_medium_low_scale_is_flagged_naming_the_new_ordinal(
        self, tmp_path, legacy_ordinal, ordinal,
    ):
        before_tag = NIT_PREFIX if ordinal == "Nit" else None
        body = make_body(tag=ordinal, before_tag=before_tag)
        finding = make_finding(prefix=f"🔴 [{legacy_ordinal}]", body=body)
        lines = violations_of(check_text(tmp_path, make_verdict(finding)))
        assert len(lines) == 1
        assert f"heading has no ordinal; it needs [{ordinal}]" in lines[0]

    def test_heading_with_no_ordinal_and_an_unknown_tag_lists_every_ordinal_of_the_new_scale(
        self, tmp_path,
    ):
        body = make_body(raw_tag_line="**[CRITICAL]**")
        finding = make_finding(prefix="[Done]", body=body)
        lines = violations_of(check_text(tmp_path, make_verdict(finding)))
        assert any(
            "[Important], [Recommended] or [Nit]" in line for line in lines
        )

    def test_ordinal_is_read_between_a_done_mark_and_a_linter_gap_mark(self, tmp_path):
        finding = make_finding(prefix="[Done]🔴 [Important][LINTER GAP]")
        assert_passes(check_text(tmp_path, make_verdict(finding)))


class TestSuggestionSection:
    def test_finding_without_a_suggestion_line_is_flagged(self, tmp_path):
        body = make_body(tag="Recommended", suggestion_label=None)
        finding = make_finding(prefix="[Recommended]", body=body)
        path = write_file(tmp_path, make_verdict(finding))
        lines = violations_of(check_script(path))
        assert len(lines) == 1
        assert lines[0].startswith(f"{path}: finding 1: ")
        assert "Suggestion" in lines[0]

    def test_suggestion_label_inside_a_code_block_does_not_count(self, tmp_path):
        fenced = "```markdown\n**Suggestion**\n```"
        body = make_body(suggestion_label=None, before_tag=None) + "\n\n" + fenced
        lines = violations_of(check_text(tmp_path, make_verdict(make_finding(body=body))))
        assert any("Suggestion" in line for line in lines)


class TestTradeOffSection:
    def test_finding_without_a_trade_off_line_is_flagged(self, tmp_path):
        body = make_body(tradeoff_label=None)
        finding = make_finding(body=body)
        path = write_file(tmp_path, make_verdict(finding))
        lines = violations_of(check_script(path))
        assert len(lines) == 1
        assert lines[0].startswith(f"{path}: finding 1: ")
        assert "Trade-off" in lines[0]

    def test_trade_off_placed_before_the_suggestion_is_flagged(self, tmp_path):
        body = "\n\n".join([
            "**🔴 [Important]**", SUMMARY, EN_TRADEOFF, TRADEOFF_TEXT,
            EN_SUGGESTION, SUGGESTION_TEXT,
        ])
        lines = violations_of(check_text(tmp_path, make_verdict(make_finding(body=body))))
        assert len(lines) == 1
        assert "after" in lines[0]


class TestNitBlockquote:
    def test_portuguese_nit_opening_with_the_subjective_prefix_passes(self, tmp_path):
        body = make_body(
            tag="Nit", before_tag=PT_NIT_PREFIX,
            suggestion_label=PT_SUGGESTION, tradeoff_label=PT_TRADEOFF,
        )
        finding = make_finding(prefix="[Nit]", body=body)
        assert_passes(check_text(tmp_path, make_verdict(finding)))

    def test_blockquote_before_a_non_nit_tag_is_flagged(self, tmp_path):
        body = make_body(tag="Recommended", before_tag=NIT_PREFIX)
        finding = make_finding(prefix="[Recommended]", body=body)
        lines = violations_of(check_text(tmp_path, make_verdict(finding)))
        assert len(lines) == 1
        assert "severity tag" in lines[0]

    def test_two_blockquote_lines_before_a_nit_tag_are_flagged(self, tmp_path):
        body = make_body(tag="Nit", before_tag=f"{NIT_PREFIX}\n> And another aside.")
        finding = make_finding(prefix="[Nit]", body=body)
        lines = violations_of(check_text(tmp_path, make_verdict(finding)))
        assert len(lines) == 1
        assert "severity tag" in lines[0]


class TestEveryFailingCheckIsReported:
    def test_finding_breaking_four_checks_reports_all_four(self, tmp_path):
        filler = "The rate is applied twice on every invoice line. " * 25
        body = "\n\n".join([
            "**CONFIRMED.** How it happens:", "**🔴 [Important]**", filler,
            EN_SUGGESTION, SUGGESTION_TEXT,
        ])
        finding = make_finding(number=7, prefix="[Recommended]", body=body)
        path = write_file(tmp_path, make_verdict(finding))
        lines = violations_of(check_script(path))
        assert len(lines) == 4
        assert all(line.startswith(f"{path}: finding 7: ") for line in lines)
        joined = "\n".join(lines)
        assert "severity tag" in joined
        assert "[Recommended]" in joined
        assert "Trade-off" in joined
        assert "1024" in joined


MISSPELLED_PRE_EXISTING_MARKERS = ["Pre-existing", "PreExisting", "pre-existing", "Pre Existing"]


class TestPreExistingMarkerSpelling:
    @pytest.mark.parametrize("marker", MISSPELLED_PRE_EXISTING_MARKERS)
    def test_finding_whose_heading_spells_the_marker_any_other_way_is_rejected_naming_the_spelling(
        self, tmp_path, marker,
    ):
        finding = make_finding(
            prefix=f"🔴 [Important][{marker}][scout]",
            body=make_body(is_pre_existing=True),
        )
        lines = violations_of(check_text(tmp_path, make_verdict(finding)))
        assert len(lines) == 1
        assert f'"[{marker}]"' in lines[0]
        assert "spelled [Pre-Existing]" in lines[0]

    @pytest.mark.parametrize("marker", MISSPELLED_PRE_EXISTING_MARKERS)
    def test_finding_whose_tag_line_spells_the_marker_any_other_way_is_rejected_naming_the_spelling(
        self, tmp_path, marker,
    ):
        body = make_body(raw_tag_line=f"**🔴 [Important] [{marker}]**")
        finding = make_finding(prefix="🔴 [Important][scout]", body=body)
        lines = violations_of(check_text(tmp_path, make_verdict(finding)))
        assert any(
            f'"[{marker}]"' in line and "spelled [Pre-Existing]" in line for line in lines
        )

    def test_both_misspelled_findings_in_one_verdict_are_each_rejected(self, tmp_path):
        first = make_finding(
            number=1, prefix="🔴 [Important][Pre-existing]", body=make_body(is_pre_existing=True),
        )
        second = make_finding(
            number=2, prefix="🔴 [Important][PreExisting]", body=make_body(is_pre_existing=True),
        )
        lines = violations_of(check_text(tmp_path, make_verdict(first, second)))
        assert any(": finding 1: " in line and "spelled [Pre-Existing]" in line for line in lines)
        assert any(": finding 2: " in line and "spelled [Pre-Existing]" in line for line in lines)


LEGACY_LAST_DAY = date(2026, 12, 25)
DAY_AFTER = date(2026, 12, 26)
LEGACY_HEADING = "### 5. [Important][refactor] `src/fees.py:42`"


def _parse_legacy_heading(today):
    text = f"## Findings\n\n{LEGACY_HEADING}\n\nbody\n"
    findings, _ = parse_findings(text, today=today)
    assert len(findings) == 1
    return findings[0]


class TestLegacyHeadingWithoutFarol:
    def test_heading_without_a_farol_is_read_on_the_last_legacy_day(self):
        finding = _parse_legacy_heading(LEGACY_LAST_DAY)
        assert finding.heading_tokens == ["Important", "refactor"]
        assert not finding.is_expired_legacy_heading

    def test_heading_without_a_farol_is_flagged_expired_the_day_after_the_last_legacy_day(self):
        finding = _parse_legacy_heading(DAY_AFTER)
        assert finding.heading_tokens == ["Important", "refactor"]
        assert finding.is_expired_legacy_heading

    def test_checker_reports_an_expired_legacy_heading_as_missing_its_farol(self):
        finding = _parse_legacy_heading(DAY_AFTER)
        body = f"{anchor_line('src/fees.py:42')}\n\n{make_body()}"
        finding.lines = [(line, False) for line in body.splitlines()]
        reasons = check_finding(finding)
        assert len(reasons) == 1
        assert "farol" in reasons[0] and "2026-12-25" in reasons[0]


ANCHOR_SHAPE = "<40-hex SHA> <path>:<start>-<end> <LEFT|RIGHT>"


def _check_on(tmp_path, today, *findings, flags=()):
    return check_script(*flags, "--today", today, write_file(tmp_path, make_verdict(*findings)))


def _merged_finding(number, prefix, anchor):
    opening = "" if anchor is None else f"{anchor}\n\n"
    severity = "Recommended" if "[Recommended]" in prefix else "Important"
    body = make_body(tag=severity)
    return f"### {number}. {prefix} Fees billed 100x too high\n\n{opening}{body}\n"


class TestFindingAnchorRequired:
    def test_finding_with_no_anchor_line_is_flagged_by_number_from_the_day_after_the_anchor_was_optional(
        self, tmp_path,
    ):
        lines = violations_of(_check_on(tmp_path, "2026-12-26", make_finding(number=3, anchor=None)))
        assert any(": finding 3: " in line and "no **Anchor** line" in line for line in lines)

    def test_finding_with_no_anchor_line_still_passes_on_the_last_day_the_anchor_is_optional(self, tmp_path):
        assert_passes(_check_on(tmp_path, "2026-12-25", make_finding(anchor=None)))

    def test_merged_finding_whose_heading_names_no_path_is_flagged_without_an_anchor_line(self, tmp_path):
        finding = _merged_finding(2, "🔴 [Important][auto-review]", None)
        lines = violations_of(_check_on(tmp_path, "2026-12-26", finding))
        assert any(": finding 2: " in line and "no **Anchor** line" in line for line in lines)

    def test_merged_finding_passes_once_its_body_anchors_the_primary_site(self, tmp_path):
        finding = _merged_finding(2, "🔴 [Important][auto-review]", anchor_line("src/billing/fees.ts:42-48"))
        assert_passes(_check_on(tmp_path, "2026-12-26", finding))

    @pytest.mark.parametrize("prefix", [
        "🟡 [Recommended][metrics]",
        "🔴 [Important][auto-review][Intent]",
        "🔴 [Important][auto-review][proof-review]",
        "🔴 [Important][verification-evidence][Pre-Existing]",
        "🟡 [Recommended][test-sdd]",
    ])
    def test_finding_with_no_code_location_passes_without_an_anchor_line(self, tmp_path, prefix):
        assert_passes(_check_on(tmp_path, "2026-12-26", _merged_finding(1, prefix, None)))

    def test_posted_thread_verdict_checked_for_format_only_passes_without_an_anchor_line(self, tmp_path):
        thread = "### 1. [auto-review] Rename the fee helper\n\n- **Thread**: PRRT_kwDOA1b2 at `src/fees.ts:42`\n"
        assert_passes(_check_on(tmp_path, "2026-12-26", thread, flags=("--format-only",)))


class TestFindingAnchorShape:
    @pytest.mark.parametrize("value,reason", [
        ("fa169db4 src/billing/fees.py:42-48 RIGHT",'SHA "fa169db4" must be a full 40-hex commit SHA'),
        (f"{REVIEWED_SHA} src/billing/fees.py:48-42 RIGHT", "range 48-42 starts after it ends"),
        (f"{REVIEWED_SHA} src/billing/fees.py:42-48 BOTH", 'side "BOTH" must be LEFT or RIGHT'),
        ("src/billing/fees.py line 42", f"must read `{ANCHOR_SHAPE}`"),
    ], ids=["short-sha", "start-after-end", "unknown-side", "off-shape"])
    def test_malformed_anchor_is_flagged_naming_the_bad_part(self, tmp_path, value, reason):
        finding = make_finding(number=4, anchor=f"**Anchor**: {value}")
        lines = violations_of(check_text(tmp_path, make_verdict(finding)))
        assert any(": finding 4: **Anchor** " in line and reason in line for line in lines), lines

    def test_left_side_anchor_on_a_finding_about_removed_lines_passes(self, tmp_path):
        finding = make_finding(anchor=anchor_line("src/billing/fees.py:42-48", side="LEFT"))
        assert_passes(check_text(tmp_path, make_verdict(finding)))
