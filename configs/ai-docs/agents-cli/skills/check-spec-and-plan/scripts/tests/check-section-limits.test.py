"""Blackbox CLI tests for check-section-limits.py.

Fixtures: none on disk. Each test writes a spec or plan to
tmp_path from the builders below.

Usage:
  ./run-tests.py configs/ai-docs/agents-cli/skills/\
check-spec-and-plan/scripts/tests/check-section-limits.test.py
"""

import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "check-section-limits.py"

FOUR_PARAGRAPHS = [
    "The sync merges two contracts into one offer.",
    "Schools see one offer instead of two.",
    "Support tickets about duplicate offers drop.",
    "The change ships behind an opt-in flag.",
]
BULLET = "- A school sees one merged offer. It lists every SKU once."


def section(name, *blocks):
    return f"---\n## {name}\n\n" + "\n\n".join(blocks) + "\n\n"


def spec_doc(
    *,
    executive=tuple(FOUR_PARAGRAPHS),
    background="A short background.",
    goals=(BULLET, BULLET),
    glossary=(BULLET, BULLET),
    stories=(BULLET, BULLET),
    requirements=(BULLET, BULLET),
):
    parts = [
        "# Spec: Merged offers\n\n",
        section("Executive Summary", *executive),
        section("Background and Context", background),
        section("Goals and Success Metrics / KPIs", *goals),
        section("Glossary", *glossary),
        section("User Stories", *stories),
        section("Non-Functional and Technical Requirements", *requirements),
    ]
    return "".join(parts)


def sentences(count):
    return " ".join(f"Sentence {number} names one offer." for number in range(1, count + 1))


def bullets(count):
    return tuple(f"- Bullet {number} names one offer." for number in range(1, count + 1))


def run_gate(tmp_path, body):
    doc = tmp_path / "doc.md"
    doc.write_text(body)
    return subprocess.run([sys.executable, str(SCRIPT), str(doc)], capture_output=True, text=True)


# Happy cases


def test_should_pass_a_spec_within_every_section_limit_and_print_each_sections_measured_counts(tmp_path):
    result = run_gate(tmp_path, spec_doc(background="One two three four five."))

    assert result.returncode == 0
    assert "Executive Summary: 4 paragraphs" in result.stdout
    assert "Background and Context: 5 words" in result.stdout
    assert "Goals and Success Metrics / KPIs: 2 bullets" in result.stdout
    assert "Glossary: 2 bullets" in result.stdout
    assert "User Stories: 2 bullets" in result.stdout
    assert "Non-Functional and Technical Requirements: 2 bullets" in result.stdout


def test_should_count_a_sentence_end_only_at_a_period_question_mark_or_exclamation_mark_followed_by_a_space_or_the_line_end_outside_code_spans_and_fenced_blocks(
    tmp_path,
):
    paragraph = "Does it merge? Yes! It lists one offer. Run `merge. now. please.` to see it\n\n```\nLine one. Line two. Line three.\n```"
    result = run_gate(tmp_path, spec_doc(executive=(paragraph, *FOUR_PARAGRAPHS[1:])))

    assert result.returncode == 0
    assert "Executive Summary: 4 paragraphs, sentences per paragraph 4, 1, 1, 1" in result.stdout


def test_should_count_a_sentence_that_ends_inside_closing_bold_or_parentheses(tmp_path):
    paragraph = "One offer is listed. (It merges both contracts.) It is **final.** Nothing else changes."
    result = run_gate(tmp_path, spec_doc(executive=(paragraph, *FOUR_PARAGRAPHS[1:])))

    assert "sentences per paragraph 4, 1, 1, 1" in result.stdout


def test_should_not_end_a_sentence_at_e_g_i_e_a_decimal_such_as_1_5_or_a_file_name_such_as_plan_md(tmp_path):
    paragraph = "List one offer, e.g. the Venda. Use version 1.5 of plan.md, i.e. the new one."
    result = run_gate(tmp_path, spec_doc(executive=(paragraph, *FOUR_PARAGRAPHS[1:])))

    assert "sentences per paragraph 2, 1, 1, 1" in result.stdout


def test_should_not_count_the_prod_check_after_deploy_line_as_an_executive_summary_paragraph_or_sentence(tmp_path):
    prod_check = "Prod check after deploy: yes. Verify the merged offer in production. Check the sync log. Watch the alert."
    result = run_gate(tmp_path, spec_doc(executive=(*FOUR_PARAGRAPHS, prod_check)))

    assert result.returncode == 0
    assert "Executive Summary: 4 paragraphs, sentences per paragraph 1, 1, 1, 1" in result.stdout


def test_should_still_fail_5_real_paragraphs_when_the_prod_check_after_deploy_line_follows(tmp_path):
    paragraphs = tuple(f"Paragraph {number} names one offer." for number in range(1, 6))
    result = run_gate(tmp_path, spec_doc(executive=(*paragraphs, "Prod check after deploy: no")))

    assert result.returncode == 1
    assert "Executive Summary: 5 paragraphs, must be exactly 4" in result.stdout


def test_should_read_the_document_kind_after_a_leading_frontmatter_block_of_comments_and_budgets(tmp_path):
    frontmatter = "---\n# performance-check budget override, approved 2026-11-21.\nwords-budget: 32768\nlines-budget: 2048\n---\n\n"
    result = run_gate(tmp_path, frontmatter + spec_doc())

    assert result.returncode == 0
    assert "Executive Summary: 4 paragraphs" in result.stdout


def test_should_skip_a_section_the_document_does_not_have_leaving_the_missing_heading_to_the_sections_gate(tmp_path):
    body = "# Spec: Merged offers\n\n" + section("Executive Summary", *FOUR_PARAGRAPHS)
    result = run_gate(tmp_path, body)

    assert (result.returncode, "Background and Context" in result.stdout) == (0, False)


# Failure cases


@pytest.mark.parametrize("paragraph_count", [3, 5])
def test_should_fail_an_executive_summary_that_does_not_hold_exactly_4_paragraphs_printing_the_count(
    tmp_path, paragraph_count
):
    paragraphs = tuple(f"Paragraph {number} names one offer." for number in range(1, paragraph_count + 1))
    result = run_gate(tmp_path, spec_doc(executive=paragraphs))

    assert result.returncode == 1
    assert f"Executive Summary: {paragraph_count} paragraphs, must be exactly 4" in result.stdout


@pytest.mark.parametrize(
    "section_name, doc",
    [
        ("Executive Summary", spec_doc(executive=(sentences(5), *FOUR_PARAGRAPHS[1:]))),
        ("Goals and Success Metrics / KPIs", spec_doc(goals=(f"- {sentences(5)}",))),
        ("Glossary", spec_doc(glossary=(f"- {sentences(5)}",))),
    ],
)
def test_should_fail_a_paragraph_or_bullet_holding_5_sentences_printing_the_count(tmp_path, section_name, doc):
    result = run_gate(tmp_path, doc)

    assert result.returncode == 1
    assert f"{section_name}: 5 sentences in one entry, at most 4 allowed" in result.stdout


def test_should_fail_a_background_and_context_section_of_513_words_printing_the_count(tmp_path):
    result = run_gate(tmp_path, spec_doc(background=" ".join(["offer"] * 513)))

    assert result.returncode == 1
    assert "Background and Context: 513 words, at most 512 allowed" in result.stdout


@pytest.mark.parametrize(
    "section_name, argument, count, limit",
    [
        ("Goals and Success Metrics / KPIs", "goals", 5, 4),
        ("Glossary", "glossary", 9, 8),
        ("User Stories", "stories", 9, 8),
        ("Non-Functional and Technical Requirements", "requirements", 9, 8),
    ],
)
def test_should_fail_a_section_with_more_bullets_than_its_limit_printing_the_count(
    tmp_path, section_name, argument, count, limit
):
    result = run_gate(tmp_path, spec_doc(**{argument: bullets(count)}))

    assert result.returncode == 1
    assert f"{section_name}: {count} bullets, at most {limit} allowed" in result.stdout


@pytest.mark.parametrize(
    "section_name, argument",
    [("Glossary", "glossary"), ("Non-Functional and Technical Requirements", "requirements")],
)
def test_should_fail_a_bullet_that_carries_a_sub_bullet(tmp_path, section_name, argument):
    nested = "- Term one names an offer.\n  - Nested detail about the offer."
    result = run_gate(tmp_path, spec_doc(**{argument: (nested, BULLET)}))

    assert result.returncode == 1
    assert f"{section_name}: sub-bullets are not allowed, found 1" in result.stdout


@pytest.mark.parametrize(
    "section_name, argument",
    [("User Stories", "stories"), ("Non-Functional and Technical Requirements", "requirements")],
)
def test_should_fail_a_section_written_as_a_prose_paragraph_instead_of_bullets(tmp_path, section_name, argument):
    result = run_gate(tmp_path, spec_doc(**{argument: (BULLET, "Schools see one merged offer, listed once.")}))

    assert result.returncode == 1
    assert f"{section_name}: 1 prose paragraphs, must be bullets" in result.stdout


def test_should_fail_a_plan_whose_technical_facts_section_holds_257_words_printing_the_count(tmp_path):
    plan = "# Plan: Merged offers\n\n" + section("Technical Facts", " ".join(["fact"] * 257))
    result = run_gate(tmp_path, plan)

    assert result.returncode == 1
    assert "Technical Facts: 257 words, at most 256 allowed" in result.stdout


def test_should_exit_2_on_a_missing_document(tmp_path):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(tmp_path / "absent.md")], capture_output=True, text=True
    )

    assert result.returncode == 2
    assert "absent.md" in result.stderr
