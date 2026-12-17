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


def spec_doc(*, executive=tuple(FOUR_PARAGRAPHS), background="A short background.", extra=()):
    parts = [
        "# Spec: Merged offers\n\n",
        section("Executive Summary", *executive),
        section("Background and Context", background),
        section("Goals and Success Metrics / KPIs", BULLET, BULLET),
        section("Glossary", BULLET, BULLET),
        section("User Stories", BULLET, BULLET),
        section("Non-Functional and Technical Requirements", BULLET, BULLET),
        *extra,
    ]
    return "".join(parts)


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
