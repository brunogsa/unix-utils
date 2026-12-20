"""Blackbox CLI tests for check-finding-bodies.py: internal
rule citations, exit codes and file handling, and the
--findings-json mode.

Usage:
  ./run-tests.py <this file>
"""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from finding_bodies_support import (
    FIX_SHA,
    NON_IMPORTANT_CAP,
    PRE_EXISTING_TAG,
    PT_NIT_PREFIX,
    PT_SUGGESTION,
    PT_TRADEOFF,
    SCRIPT,
    anchor_line,
    assert_passes,
    check_findings_json,
    check_script,
    check_text,
    make_body,
    make_finding,
    make_json_finding,
    make_pt_body,
    make_verdict,
    padded_body,
    run_findings_json,
    run_script,
    violations_of,
    write_file,
    write_json_file,
)

PT_SUMMARY = "As tarifas saem 100 vezes maiores porque a unidade da taxa está errada."

PT_CITING_SUMMARY = (
    "resolveLargeMessageBody usa o verbo vago resolve, que o code-standards"
    " pede para trocar por um verbo que nomeie a operação."
)


class TestExitCodesAndFiles:
    def test_no_arguments_exits_two_with_usage_on_stderr(self):
        result = run_script()
        assert result.returncode == 2
        assert "usage" in result.stderr.lower()

    def test_unreadable_path_exits_two_naming_it_on_stderr(self, tmp_path):
        missing = tmp_path / "verdict_missing.md"
        result = run_script(missing)
        assert result.returncode == 2
        assert str(missing) in result.stderr

    def test_one_unreadable_path_among_valid_ones_still_exits_two(self, tmp_path):
        good = write_file(tmp_path, make_verdict(make_finding()))
        result = run_script(good, tmp_path / "verdict_missing.md")
        assert result.returncode == 2

    def test_violations_in_two_files_are_each_reported_under_their_own_path(self, tmp_path):
        first = write_file(tmp_path, make_verdict(make_finding(prefix="[Nit]")), "verdict_a.md")
        second = write_file(tmp_path, make_verdict(make_finding(prefix="[Recommended]")), "verdict_b.md")
        lines = violations_of(run_script(first, second))
        assert len(lines) == 2
        assert lines[0].startswith(f"{first}: finding 1: ")
        assert lines[1].startswith(f"{second}: finding 1: ")

    def test_clean_file_beside_a_failing_one_contributes_no_lines(self, tmp_path):
        clean = write_file(tmp_path, make_verdict(make_finding()), "verdict_clean.md")
        failing = write_file(tmp_path, make_verdict(make_finding(prefix="[Nit]")), "verdict_bad.md")
        lines = violations_of(run_script(clean, failing))
        assert len(lines) == 1
        assert lines[0].startswith(f"{failing}: ")

    def test_clean_file_passes_when_run_in_isolated_mode_from_another_directory(self, tmp_path):
        # Isolated mode (-I) leaves the script's own
        # directory off sys.path, and the reviewer legs
        # run this check that way.
        clean = write_file(tmp_path, make_verdict(make_finding()))
        result = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), str(clean)],
            capture_output=True, text=True, encoding="utf-8", cwd=tmp_path,
        )
        assert_passes(result)

    def test_today_that_is_no_iso_date_exits_two_with_usage_on_stderr(self, tmp_path):
        result = run_script("--today", "26/12/2026", write_file(tmp_path, make_verdict(make_finding())))
        assert result.returncode == 2
        assert "--today" in result.stderr


APPLIED_LINE = f"APPLIED ({FIX_SHA[:8]}) - the rate is divided by 100 before billing."
FIX_ANCHOR = anchor_line("src/billing/fees.py:43-44", sha=FIX_SHA, label="**Fix anchor**")


def _with_outcome(*lines):
    return make_finding(number=5, body="\n\n".join([make_body(), *lines]))


def _check_on(tmp_path, today, finding):
    return check_text(tmp_path, make_verdict(finding), "--today", today)


class TestFixAnchor:
    def test_applied_finding_with_a_fix_anchor_passes(self, tmp_path):
        path = write_file(tmp_path, make_verdict(_with_outcome(APPLIED_LINE, FIX_ANCHOR)))
        assert_passes(check_script("--today", "2026-12-26", path))

    @pytest.mark.parametrize("outcome", [
        [], ["SKIPPED (the rate is already a fraction upstream)"], ["INVALID (the rate is stored as a fraction)"],
    ], ids=["no-outcome", "skipped", "invalid"])
    def test_fix_anchor_on_a_finding_with_no_applied_outcome_is_flagged(self, tmp_path, outcome):
        lines = violations_of(check_text(tmp_path, make_verdict(_with_outcome(*outcome, FIX_ANCHOR))))
        assert any(": finding 5: " in line and "**Fix anchor** line needs an APPLIED (" in line for line in lines)

    def test_applied_finding_with_no_fix_anchor_is_flagged_from_the_day_after_the_anchor_was_optional(
        self, tmp_path,
    ):
        lines = violations_of(_check_on(tmp_path, "2026-12-26", _with_outcome(APPLIED_LINE)))
        assert any(": finding 5: " in line and "no **Fix anchor** line" in line for line in lines)

    def test_applied_finding_with_no_fix_anchor_still_passes_on_the_last_day_the_anchor_is_optional(
        self, tmp_path,
    ):
        assert_passes(_check_on(tmp_path, "2026-12-25", _with_outcome(APPLIED_LINE)))

    def test_fix_anchor_with_a_short_sha_is_flagged_naming_the_fix_anchor(self, tmp_path):
        short = anchor_line("src/billing/fees.py:43-44", sha=FIX_SHA[:8], label="**Fix anchor**")
        lines = violations_of(check_text(tmp_path, make_verdict(_with_outcome(APPLIED_LINE, short))))
        assert any(": finding 5: **Fix anchor** SHA " in line and "40-hex" in line for line in lines)


class TestInternalRuleCitations:
    def test_portuguese_body_justified_by_a_standards_skill_is_flagged_naming_it(
        self, tmp_path,
    ):
        body = make_pt_body(PT_CITING_SUMMARY)
        path = write_file(tmp_path, make_verdict(make_finding(body=body)))
        lines = violations_of(check_script(path))
        assert len(lines) == 1
        assert lines[0].startswith(f"{path}: finding 1: ")
        assert '"code-standards"' in lines[0]
        assert "state the principle" in lines[0]

    @pytest.mark.parametrize("citation", [
        "per CLAUDE.md",
        "as AGENTS.md requires",
        "see review-principles",
        "the review-checklists entry says so",
        "the common-preamble forbids it",
        "~/.claude/skills/test-standards/SKILL.md says so",
    ])
    def test_english_body_justified_by_a_private_rule_file_is_flagged(
        self, tmp_path, citation,
    ):
        body = make_body(summary=f"Fees come out 100x too high, which is wrong {citation}.")
        lines = violations_of(check_text(tmp_path, make_verdict(make_finding(body=body))))
        assert lines
        assert all("internal rule source" in line for line in lines)

    def test_each_distinct_cited_source_gets_its_own_reason(self, tmp_path):
        body = make_body(summary="Both code-standards and CLAUDE.md, and code-standards again, say so.")
        lines = violations_of(check_text(tmp_path, make_verdict(make_finding(body=body))))
        assert len(lines) == 2
        assert any('"code-standards"' in line for line in lines)
        assert any('"CLAUDE.md"' in line for line in lines)

    def test_source_named_only_inside_a_code_block_passes(self, tmp_path):
        suggestion = "```diff\n-# see code-standards in CLAUDE.md\n+fee = total * rate / 100\n```"
        body = make_body(suggestion_text=suggestion)
        assert_passes(check_text(tmp_path, make_verdict(make_finding(body=body))))

    def test_finding_on_the_cited_file_itself_may_name_it(self, tmp_path):
        finding = make_finding(
            body=make_pt_body(PT_CITING_SUMMARY),
            location="configs/ai-docs/agents-cli/skills/code-standards/SKILL.md:12-14",
        )
        assert_passes(check_text(tmp_path, make_verdict(finding)))

    def test_finding_on_a_hook_may_cite_its_installed_path_under_home_claude(self, tmp_path):
        body = make_body(summary="Fees come out 100x too high in ~/.claude/hooks/x.sh when the rate is read.")
        finding = make_finding(body=body, location="configs/ai-docs/agents-cli/hooks/x.sh:12-14")
        assert_passes(check_text(tmp_path, make_verdict(finding)))

    def test_finding_on_a_hook_citing_a_different_home_claude_rule_file_is_flagged(
        self, tmp_path,
    ):
        body = make_body(summary="Fees come out 100x too high per ~/.claude/skills/code-standards/SKILL.md.")
        finding = make_finding(body=body, location="configs/ai-docs/agents-cli/hooks/x.sh:12-14")
        lines = violations_of(check_text(tmp_path, make_verdict(finding)))
        assert any("internal rule source" in line for line in lines)

    def test_body_stating_the_principle_without_citing_a_source_passes(self, tmp_path):
        summary = (
            "resolveLargeMessageBody usa o verbo vago resolve: quem lê precisa abrir o corpo"
            " para saber se a função baixa, decodifica ou valida a mensagem."
        )
        body = make_pt_body(summary)
        assert_passes(check_text(tmp_path, make_verdict(make_finding(body=body))))


class TestStandardsNamesUnderReview:
    """A `-standards` word that names the code under review, not
    a rule file cited as authority."""

    def test_test_fixture_skill_names_that_no_installed_skill_has_pass(self, tmp_path):
        summary = (
            "Probe: `aaa-standards` at `090` plus `zzz-standards` at 1 instruction"
            " against budget 0 reports 0 instructions, so the overage is missed."
        )
        body = make_body(summary=summary)
        assert_passes(check_text(tmp_path, make_verdict(make_finding(body=body))))

    def test_test_file_whose_name_contains_a_standards_word_passes(self, tmp_path):
        summary = (
            "test-check-standards-instructions-budget.sh never runs a skill at its"
            " exact budget, so an off-by-one in the limit compare ships unnoticed."
        )
        body = make_body(summary=summary)
        assert_passes(check_text(tmp_path, make_verdict(make_finding(body=body))))

    def test_installed_skill_named_inside_quoted_code_passes(self, tmp_path):
        summary = (
            '`STANDARDS_SUBTOTAL_EXCLUDED="skill-standards agent-standards"` drops both'
            " skills from the subtotal, so their growth never reaches the budget."
        )
        body = make_body(summary=summary)
        assert_passes(check_text(tmp_path, make_verdict(make_finding(body=body))))

    @pytest.mark.parametrize("citation", [
        "`code-standards` says so",
        "`code-standards/SKILL.md` says so",
        "skills/code-standards/SKILL.md says so",
    ])
    def test_installed_skill_cited_as_authority_in_a_code_span_or_path_is_flagged(
        self, tmp_path, citation,
    ):
        body = make_body(summary=f"Fees come out 100x too high, which is wrong: {citation}.")
        lines = violations_of(check_text(tmp_path, make_verdict(make_finding(body=body))))
        assert any('"code-standards"' in line for line in lines)


class TestFindingsJsonMode:
    def test_array_of_well_formed_portuguese_bodies_passes(self, tmp_path):
        nit = make_body(
            tag="Nit", before_tag=PT_NIT_PREFIX,
            suggestion_label=PT_SUGGESTION, tradeoff_label=PT_TRADEOFF,
        )
        findings = [make_json_finding(), make_json_finding(body=nit, line=7, severity="low")]
        assert_passes(run_findings_json(write_json_file(tmp_path, findings)))

    def test_pre_existing_marker_in_the_severity_line_passes(self, tmp_path):
        body = make_body(tag="Recommended", is_pre_existing=True, summary=PT_SUMMARY)
        finding = make_json_finding(body=body)
        assert_passes(check_findings_json(write_json_file(tmp_path, [finding])))

    def test_pre_existing_marker_in_the_problem_paragraph_is_rejected(self, tmp_path):
        body = make_body(tag="Recommended", summary=f"{PRE_EXISTING_TAG} {PT_SUMMARY}")
        path = write_json_file(tmp_path, [make_json_finding(body=body)])
        lines = violations_of(check_findings_json(path))
        assert len(lines) == 1
        assert f"{PRE_EXISTING_TAG} must appear immediately after the severity tag" in lines[0]

    def test_problem_paragraph_can_quote_the_marker_as_code(self, tmp_path):
        body = make_body(tag="Recommended", summary=f"O código retorna `{PRE_EXISTING_TAG}`.")
        finding = make_json_finding(body=body)
        assert_passes(check_findings_json(write_json_file(tmp_path, [finding])))

    def test_body_over_the_512_char_cap_is_flagged_with_its_index_path_and_line(self, tmp_path):
        long_body = padded_body(NON_IMPORTANT_CAP + 1, "Recommended")
        findings = [
            make_json_finding(),
            make_json_finding(body=long_body, path="src/orders/validate.py", line=18),
        ]
        path = write_json_file(tmp_path, findings)
        lines = violations_of(check_findings_json(path))
        assert len(lines) == 1
        assert lines[0].startswith(f"{path}: finding 2 (src/orders/validate.py:18): ")
        assert "513" in lines[0] and "512" in lines[0]

    def test_body_breaking_the_tag_and_section_layout_is_flagged(self, tmp_path):
        body = "**CONFIRMADO.** A taxa é aplicada duas vezes.\n\n" + make_body(
            tag="Recommended", suggestion_label=None, tradeoff_label=None,
        )
        path = write_json_file(tmp_path, [make_json_finding(body=body)])
        joined = "\n".join(violations_of(check_findings_json(path)))
        assert "severity tag" in joined
        assert "Sugestão" in joined
        assert "Trade-off" in joined

    @pytest.mark.parametrize("severity,wire_severity", [
        ("Important", "high"),
        ("Recommended", "medium"),
        ("Nit", "low"),
    ])
    def test_portuguese_body_led_by_its_english_farol_tag_passes(
        self, tmp_path, severity, wire_severity,
    ):
        body = make_body(
            tag=severity, summary=PT_SUMMARY,
            before_tag=PT_NIT_PREFIX if severity == "Nit" else None,
            suggestion_label=PT_SUGGESTION, tradeoff_label=PT_TRADEOFF,
        )
        finding = make_json_finding(body=body, severity=wire_severity)
        assert_passes(check_findings_json(write_json_file(tmp_path, [finding])))

    def test_portuguese_body_led_by_the_portuguese_important_tag_is_flagged(self, tmp_path):
        body = make_body(
            raw_tag_line="**[IMPORTANTE]**", summary=PT_SUMMARY,
            suggestion_label=PT_SUGGESTION, tradeoff_label=PT_TRADEOFF,
        )
        path = write_json_file(tmp_path, [make_json_finding(body=body)])
        joined = "\n".join(violations_of(check_findings_json(path)))
        assert "severity tag" in joined

    def test_body_citing_an_internal_rule_source_is_flagged(self, tmp_path):
        path = write_json_file(tmp_path, [make_json_finding(body=make_pt_body(PT_CITING_SUMMARY))])
        lines = violations_of(run_findings_json(path))
        assert lines == [
            f'{path}: finding 1 (src/billing/fees.py:42): body cites internal rule source'
            ' "code-standards"; state the principle and why it matters for this code instead'
        ]

    def test_body_on_the_cited_file_itself_may_name_it(self, tmp_path):
        finding = make_json_finding(
            body=make_pt_body(PT_CITING_SUMMARY),
            path="configs/ai-docs/agents-cli/skills/code-standards/SKILL.md",
        )
        assert_passes(check_findings_json(write_json_file(tmp_path, [finding])))

    def test_heading_checks_do_not_apply_since_a_json_finding_has_no_heading(self, tmp_path):
        path = write_json_file(tmp_path, [make_json_finding(severity="low")])
        assert_passes(check_findings_json(path))

    def test_empty_array_passes(self, tmp_path):
        assert_passes(check_findings_json(write_json_file(tmp_path, [])))


class TestFindingsJsonModeErrors:
    @pytest.mark.parametrize("content,expected", [
        ("[{\"path\": ", "invalid JSON"),
        ('{"path": "a.py", "body": "x"}', "array"),
        ('[{"path": "a.py", "line": 1}]', "body"),
        ('[{"line": 1, "body": "x"}]', "path"),
        ('["just a string"]', "body"),
    ])
    def test_malformed_findings_file_exits_two_explaining_why_on_stderr(
        self, tmp_path, content, expected,
    ):
        path = write_file(tmp_path, content, "wave4-findings.json")
        result = check_findings_json(path)
        assert result.returncode == 2, (result.stdout, result.stderr)
        assert expected in result.stderr
        assert str(path) in result.stderr

    def test_missing_findings_file_exits_two_naming_it_on_stderr(self, tmp_path):
        missing = tmp_path / "wave4-findings.json"
        result = run_findings_json(missing)
        assert result.returncode == 2
        assert str(missing) in result.stderr

    def test_verdict_paths_together_with_findings_json_is_a_usage_error(self, tmp_path):
        verdict = write_file(tmp_path, make_verdict(make_finding()))
        findings = write_json_file(tmp_path, [make_json_finding()])
        result = run_script(verdict, "--findings-json", findings)
        assert result.returncode == 2
        assert "usage" in result.stderr.lower()
