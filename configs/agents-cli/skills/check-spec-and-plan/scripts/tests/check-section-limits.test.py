import importlib.util
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
SCRIPT = SCRIPTS / "check-section-limits.py"
CLI_SCRIPT = CHECKOUT_SCRIPTS / SCRIPT.name

FOUR_PARAGRAPHS = [
    "The sync merges two contracts into one offer.",
    "Schools see one offer instead of two.",
    "Support tickets about duplicate offers drop.",
    "The change ships behind an opt-in flag.",
]
BULLET = "- A school sees one merged offer. It lists every SKU once."


def section(name, *blocks):
    return f"---\n## {name}\n\n" + "\n\n".join(blocks) + "\n\n"


def spec_doc(section_name: str | None = None, *blocks: str):
    sections = {
        "Executive Summary": tuple(FOUR_PARAGRAPHS),
        "Background and Context": ("A short background.",),
        "Goals and Success Metrics / KPIs": (BULLET, BULLET),
        "Glossary": (BULLET, BULLET),
        "User Stories": (BULLET, BULLET),
        "Non-Functional and Technical Requirements": (BULLET, BULLET),
    }
    if section_name is not None:
        sections[section_name] = blocks
    return "# Spec: Merged offers\n\n" + "".join(section(name, *content) for name, content in sections.items())


def sentences(count):
    return " ".join(f"Sentence {number} names one offer." for number in range(1, count + 1))


def bullets(count):
    return tuple(f"- Bullet {number} names one offer." for number in range(1, count + 1))


def run_gate(tmp_path, body):
    doc = tmp_path / "doc.md"
    doc.write_text(body, encoding="utf-8")
    return run_checker(str(doc))


def run_checker(*args):
    spec = importlib.util.spec_from_file_location("check-section-limits", SCRIPT)
    assert spec is not None and spec.loader is not None
    checker = importlib.util.module_from_spec(spec)
    checker.__file__ = str(CLI_SCRIPT)
    spec.loader.exec_module(checker)
    arguments = list(args)
    with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()) as stderr:
        status = checker.main(arguments)
    return subprocess.CompletedProcess(arguments, status, stdout.getvalue(), stderr.getvalue())


# Happy cases


def test_prints_how_to_check_a_document_when_asked_for_help():
    result = run_checker("--help")

    assert result.returncode == 0
    assert "Usage:\n  check-section-limits.py <doc>" in result.stdout
    assert result.stderr == ""


def test_should_pass_a_spec_within_every_section_limit_and_print_each_sections_measured_counts(tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text(spec_doc("Background and Context", "One two three four five."), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(CLI_SCRIPT), str(doc)], capture_output=True, text=True
    )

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
    result = run_gate(tmp_path, spec_doc("Executive Summary", paragraph, *FOUR_PARAGRAPHS[1:]))

    assert result.returncode == 0
    assert "Executive Summary: 4 paragraphs, sentences per paragraph 4, 1, 1, 1" in result.stdout


def test_should_count_a_sentence_that_ends_inside_closing_bold_or_parentheses(tmp_path):
    paragraph = "One offer is listed. (It merges both contracts.) It is **final.** Nothing else changes."
    result = run_gate(tmp_path, spec_doc("Executive Summary", paragraph, *FOUR_PARAGRAPHS[1:]))

    assert "sentences per paragraph 4, 1, 1, 1" in result.stdout


def test_should_not_end_a_sentence_at_e_g_i_e_a_decimal_such_as_1_5_or_a_file_name_such_as_plan_md(tmp_path):
    paragraph = "List one offer, e.g. the Venda. Use version 1.5 of plan.md, i.e. the new one."
    result = run_gate(tmp_path, spec_doc("Executive Summary", paragraph, *FOUR_PARAGRAPHS[1:]))

    assert "sentences per paragraph 2, 1, 1, 1" in result.stdout


@pytest.mark.parametrize("kind", ["Spec", "Plan"])
def test_production_check_metadata_does_not_consume_an_executive_summary_paragraph(tmp_path, kind):
    header = f"# {kind}: Merged offers\n\nProd check after deploy: yes\n\n"
    result = run_gate(tmp_path, header + section("Executive Summary", *FOUR_PARAGRAPHS))

    assert result.returncode == 0
    assert "Executive Summary: 4 paragraphs, sentences per paragraph 1, 1, 1, 1" in result.stdout


@pytest.mark.parametrize("kind", ["Spec", "Plan"])
def test_should_still_fail_5_real_paragraphs_after_production_check_metadata(tmp_path, kind):
    paragraphs = tuple(f"Paragraph {number} names one offer." for number in range(1, 6))
    header = f"# {kind}: Merged offers\n\nProd check after deploy: no\n\n"
    result = run_gate(tmp_path, header + section("Executive Summary", *paragraphs))

    assert result.returncode == 1
    assert "Executive Summary: 5 paragraphs, at most 4 allowed" in result.stdout


def test_should_read_the_document_kind_after_a_leading_frontmatter_block_of_comments_and_budgets(tmp_path):
    frontmatter = "---\n# performance-check budget override, approved 2026-11-21.\nwords-budget: 32768\nlines-budget: 2048\n---\n\n"
    result = run_gate(tmp_path, frontmatter + spec_doc())

    assert result.returncode == 0
    assert "Executive Summary: 4 paragraphs" in result.stdout


def test_should_skip_a_section_the_document_does_not_have_leaving_the_missing_heading_to_the_sections_gate(tmp_path):
    body = "# Spec: Merged offers\n\n" + section("Executive Summary", *FOUR_PARAGRAPHS)
    result = run_gate(tmp_path, body)

    assert (result.returncode, "Background and Context" in result.stdout) == (0, False)


def test_counts_goals_after_fenced_heading_examples_and_ends_at_the_next_real_top_heading(tmp_path):
    body = (
        "# Spec: Merged offers\n\n"
        + section("Goals and Success Metrics / KPIs", BULLET, "```markdown\n## Glossary\n# Example\n```", BULLET)
        + f"# Appendix\n\n{BULLET}\n"
    )
    result = run_gate(tmp_path, body)

    assert result.returncode == 0
    assert "Goals and Success Metrics / KPIs: 2 bullets" in result.stdout.splitlines()
    assert "Glossary" not in result.stdout


def test_accepts_background_and_goals_at_their_exact_limits(tmp_path):
    body = (
        "# Spec: Merged offers\n\n"
        + section("Background and Context", "- " + " ".join(["offer"] * 511))
        + section("Goals and Success Metrics / KPIs", *bullets(4))
    )
    result = run_gate(tmp_path, body)

    assert result.returncode == 0
    assert "Background and Context: 512 words" in result.stdout.splitlines()
    assert "Goals and Success Metrics / KPIs: 4 bullets" in result.stdout.splitlines()


def test_counts_sentences_in_wrapped_paragraphs_and_unpunctuated_paragraphs(tmp_path):
    wrapped = "Schools see one offer.\nIt lists every SKU."
    unpunctuated = "Pending confirmation"
    result = run_gate(tmp_path, spec_doc("Executive Summary", wrapped, unpunctuated, *FOUR_PARAGRAPHS[2:]))

    assert result.returncode == 0
    assert "Executive Summary: 4 paragraphs, sentences per paragraph 2, 1, 1, 1" in result.stdout.splitlines()


def test_accepts_a_goal_with_four_sentences_and_a_leading_abbreviation(tmp_path):
    goal = "- e.g. Show one offer. List each SKU. Keep the original price. Record the merge."
    result = run_gate(tmp_path, spec_doc("Goals and Success Metrics / KPIs", goal))

    assert result.returncode == 0
    assert "Goals and Success Metrics / KPIs: 1 bullets" in result.stdout.splitlines()


# Failure cases


SHARED_PROSE_SECTIONS = (
    ("Spec", "Executive Summary"),
    ("Plan", "Executive Summary"),
    ("Spec", "Background and Context"),
    ("Spec", "Context Diagram"),
)


@pytest.mark.parametrize("kind,name", SHARED_PROSE_SECTIONS)
@pytest.mark.parametrize("paragraph_count", [1, 3, 4])
def test_accepts_up_to_four_short_paragraphs_in_each_explanatory_section(
    tmp_path, kind, name, paragraph_count
):
    paragraphs = tuple(sentences(4) for _ in range(paragraph_count))
    result = run_gate(tmp_path, f"# {kind}: Merged offers\n\n" + section(name, *paragraphs))

    assert result.returncode == 0, result.stdout
    assert f"{name}: {paragraph_count} paragraphs" in result.stdout


@pytest.mark.parametrize("kind,name", SHARED_PROSE_SECTIONS)
def test_rejects_a_fifth_paragraph_in_each_explanatory_section(tmp_path, kind, name):
    result = run_gate(tmp_path, f"# {kind}: Merged offers\n\n" + section(name, *FOUR_PARAGRAPHS, "One more offer."))

    assert result.returncode == 1, result.stdout
    assert f"{name}: 5 paragraphs, at most 4 allowed" in result.stdout


@pytest.mark.parametrize("kind,name", SHARED_PROSE_SECTIONS)
def test_rejects_a_fifth_sentence_in_one_explanatory_paragraph(tmp_path, kind, name):
    result = run_gate(tmp_path, f"# {kind}: Merged offers\n\n" + section(name, sentences(5)))

    assert result.returncode == 1, result.stdout
    assert f"{name}: 5 sentences in one entry, at most 4 allowed" in result.stdout


@pytest.mark.parametrize("kind,name", SHARED_PROSE_SECTIONS)
def test_excludes_diagrams_code_tables_and_links_from_explanatory_paragraph_counts(tmp_path, kind, name):
    diagram = "```mermaid\nflowchart TD\n    Input --> Validation\n```"
    code = "```markdown\n## Background and Context\n" + sentences(5) + "\n```"
    table = "| Option | Meaning |\n|---|---|\n| Merge | " + sentences(5) + " |"
    blocks = (diagram, *FOUR_PARAGRAPHS, code, table, "[Task 1]: #merge-offers")
    result = run_gate(tmp_path, f"# {kind}: Merged offers\n\n" + section(name, *blocks))

    assert result.returncode == 0, result.stdout
    assert f"{name}: 4 paragraphs, sentences per paragraph 1, 1, 1, 1" in result.stdout.splitlines()


def test_accepts_a_context_diagram_without_explanatory_paragraphs(tmp_path):
    diagram = "```mermaid\nflowchart TD\n    Input --> Validation\n```"
    result = run_gate(tmp_path, "# Spec: Merged offers\n\n" + section("Context Diagram", diagram))

    assert result.returncode == 0, result.stdout
    assert "Context Diagram: 0 paragraphs" in result.stdout


@pytest.mark.parametrize(
    "section_name, doc",
    [
        ("Executive Summary", spec_doc("Executive Summary", sentences(5), *FOUR_PARAGRAPHS[1:])),
        ("Goals and Success Metrics / KPIs", spec_doc("Goals and Success Metrics / KPIs", f"- {sentences(5)}")),
        ("Glossary", spec_doc("Glossary", f"- {sentences(5)}")),
    ],
)
def test_should_fail_a_paragraph_or_bullet_holding_5_sentences_printing_the_count(tmp_path, section_name, doc):
    result = run_gate(tmp_path, doc)

    assert result.returncode == 1
    assert f"{section_name}: 5 sentences in one entry, at most 4 allowed" in result.stdout


def test_should_fail_a_background_and_context_section_of_513_words_printing_the_count(tmp_path):
    result = run_gate(tmp_path, spec_doc("Background and Context", " ".join(["offer"] * 513)))

    assert result.returncode == 1
    assert "Background and Context: 513 words, at most 512 allowed" in result.stdout


@pytest.mark.parametrize(
    "section_name, count, limit",
    [
        ("Goals and Success Metrics / KPIs", 5, 4),
        ("Glossary", 9, 8),
        ("User Stories", 9, 8),
        ("Non-Functional and Technical Requirements", 9, 8),
    ],
)
def test_should_fail_a_section_with_more_bullets_than_its_limit_printing_the_count(
    tmp_path, section_name, count, limit
):
    result = run_gate(tmp_path, spec_doc(section_name, *bullets(count)))

    assert result.returncode == 1
    assert f"{section_name}: {count} bullets, at most {limit} allowed" in result.stdout


@pytest.mark.parametrize(
    "section_name",
    ["Glossary", "Non-Functional and Technical Requirements"],
)
def test_should_fail_a_bullet_that_carries_a_sub_bullet(tmp_path, section_name):
    nested = "- Term one names an offer.\n  - Nested detail about the offer."
    result = run_gate(tmp_path, spec_doc(section_name, nested, BULLET))

    assert result.returncode == 1
    assert f"{section_name}: sub-bullets are not allowed, found 1" in result.stdout


@pytest.mark.parametrize(
    "section_name",
    ["User Stories", "Non-Functional and Technical Requirements"],
)
def test_should_fail_a_section_written_as_a_prose_paragraph_instead_of_bullets(tmp_path, section_name):
    result = run_gate(tmp_path, spec_doc(section_name, BULLET, "Schools see one merged offer, listed once."))

    assert result.returncode == 1
    assert f"{section_name}: 1 prose paragraphs, must be bullets" in result.stdout


@pytest.mark.parametrize("prose", ["A", "A school sees one offer."])
def test_reports_prose_at_the_end_of_user_stories_without_a_trailing_blank_line(tmp_path, prose):
    body = f"# Spec: Merged offers\n\n## User Stories\n\n{prose}"
    result = run_gate(tmp_path, body)

    assert result.returncode == 1
    assert f"{tmp_path / 'doc.md'}: User Stories: 1 prose paragraphs, must be bullets" in result.stdout.splitlines()


def test_reports_a_fifth_goal_sentence_on_a_bullet_continuation(tmp_path):
    goal = f"- {sentences(4)}\n  Confirm the merge."
    result = run_gate(tmp_path, spec_doc("Goals and Success Metrics / KPIs", goal))

    assert result.returncode == 1
    assert "Goals and Success Metrics / KPIs: 5 sentences in one entry, at most 4 allowed" in result.stdout


def test_should_fail_a_plan_whose_technical_facts_section_holds_257_words_printing_the_count(tmp_path):
    plan = "# Plan: Merged offers\n\n" + section("Technical Facts", " ".join(["fact"] * 257))
    result = run_gate(tmp_path, plan)

    assert result.returncode == 1
    assert "Technical Facts: 257 words, at most 256 allowed" in result.stdout


@pytest.mark.parametrize("words,expected_exit", [(256, 0), (257, 1)])
def test_as_is_section_has_a_limit_of_256_rendered_words(tmp_path, words, expected_exit):
    diagram = "```mermaid\nflowchart TD\n    Input --> Validation\n```"
    prose = "- " + " ".join(["offer"] * (words - 13))
    plan = (
        "# Plan: Merged offers\n\n"
        + section("AS-IS", diagram, "<!-- This hidden comment must not count. -->", prose)
        + section("TO-BE", "Proposed merge.")
    )
    result = run_gate(tmp_path, plan)

    assert result.returncode == expected_exit, result.stdout
    assert f"AS-IS: {words} words" in result.stdout.splitlines()
    assert (f"AS-IS: {words} words, at most 256 allowed" in result.stdout) == bool(expected_exit)


PLAN_PROSE_SECTIONS = ("AS-IS", "Architecture", "Interfaces & Boundaries", "General Flow")


def plan_prose_doc(section_name=None, blocks=()):
    contents = {
        name: (sentences(4),) * 4 for name in PLAN_PROSE_SECTIONS
    }
    if section_name is not None:
        contents[section_name] = blocks
    return (
        "# Plan: Merged offers\n\n"
        + section("AS-IS", *contents["AS-IS"])
        + "## TO-BE\n\n"
        + "".join(
            f"### {name}\n\n" + "\n\n".join(contents[name]) + "\n\n"
            for name in PLAN_PROSE_SECTIONS[1:]
        )
    )


@pytest.mark.parametrize("name", ["Executive Summary", "Background and Context", "Context Diagram", *PLAN_PROSE_SECTIONS])
@pytest.mark.parametrize("words,expected_exit", [(64, 0), (65, 1)])
def test_each_short_paragraph_allows_up_to_64_words_across_lines(tmp_path, name, words, expected_exit):
    paragraph = "offer " * 32 + "\n" + " ".join(["offer"] * (words - 32))
    body = plan_prose_doc(name, (paragraph,)) if name in PLAN_PROSE_SECTIONS else spec_doc(name, paragraph)
    result = run_gate(tmp_path, body)

    assert result.returncode == expected_exit, result.stdout
    if expected_exit:
        assert f"{name}: 65 words in one paragraph, at most 64 allowed" in result.stdout


@pytest.mark.parametrize("example", ["  ```markdown\n## Example\n  ```", "~~~~text\n~~~\n## Example\n~~~~"])
def test_a_quoted_heading_cannot_hide_overlong_summary_prose(tmp_path, example):
    body = spec_doc("Executive Summary", example, " ".join(["offer"] * 65))
    result = run_gate(tmp_path, body)

    assert result.returncode == 1, result.stdout
    assert "Executive Summary: 65 words in one paragraph" in result.stdout


def test_excludes_an_indented_code_sample_from_the_short_paragraph_limit(tmp_path):
    example = "  ```text\n" + " ".join(["offer"] * 65) + "\n  ```"
    result = run_gate(tmp_path, spec_doc("Executive Summary", example, "Release the fix."))

    assert result.returncode == 0, result.stdout
    assert "Executive Summary: 1 paragraphs" in result.stdout


def test_accepts_four_paragraphs_of_four_sentences_in_each_plan_section_independently(tmp_path):
    result = run_gate(tmp_path, plan_prose_doc())

    assert result.returncode == 0, result.stdout
    for name in PLAN_PROSE_SECTIONS:
        assert f"{name}: 4 paragraphs, sentences per paragraph 4, 4, 4, 4" in result.stdout.splitlines()


@pytest.mark.parametrize("name", PLAN_PROSE_SECTIONS)
def test_rejects_five_paragraphs_in_any_plan_design_section(tmp_path, name):
    result = run_gate(tmp_path, plan_prose_doc(name, tuple(FOUR_PARAGRAPHS) + ("One more offer.",)))

    assert result.returncode == 1, result.stdout
    assert f"{name}: 5 paragraphs, at most 4 allowed" in result.stdout


@pytest.mark.parametrize("name", PLAN_PROSE_SECTIONS)
def test_rejects_five_sentences_in_a_single_plan_design_paragraph(tmp_path, name):
    result = run_gate(tmp_path, plan_prose_doc(name, (sentences(5),)))

    assert result.returncode == 1, result.stdout
    assert f"{name}: 5 sentences in one entry, at most 4 allowed" in result.stdout


@pytest.mark.parametrize("name", PLAN_PROSE_SECTIONS)
def test_excludes_diagrams_code_tables_and_reference_definitions_from_plan_prose_limits(tmp_path, name):
    diagram = "```mermaid\nflowchart TD\n    Input --> Validation\n```"
    example = "```markdown\n### General Flow\n## AS-IS\n" + sentences(5) + "\n```"
    table = "| Option | Meaning |\n|---|---|\n| Merge | " + sentences(5) + " |"
    references = "[Task 1]: #merge-offers\n[Task 2]: #verify-merge"
    blocks = (diagram, *FOUR_PARAGRAPHS, example, table, references)
    result = run_gate(tmp_path, plan_prose_doc(name, blocks))

    assert result.returncode == 0, result.stdout
    assert f"{name}: 4 paragraphs, sentences per paragraph 1, 1, 1, 1" in result.stdout.splitlines()


def test_accepts_a_plan_design_with_only_diagrams(tmp_path):
    diagram = "```mermaid\nflowchart TD\n    Input --> Validation\n```"
    plan = (
        "# Plan: Merged offers\n\n"
        + section("AS-IS", diagram)
        + "## TO-BE\n\n"
        + f"### Architecture\n\n{diagram}\n\n"
        + f"### Interfaces & Boundaries\n\n{diagram}\n\n"
        + f"### General Flow\n\n{diagram}\n"
    )
    result = run_gate(tmp_path, plan)

    assert result.returncode == 0, result.stdout
    for name in PLAN_PROSE_SECTIONS:
        assert f"{name}: 0 paragraphs" in result.stdout


@pytest.mark.parametrize("name", PLAN_PROSE_SECTIONS[1:])
@pytest.mark.parametrize("words,expected_exit", [(256, 0), (257, 1)])
def test_each_to_be_section_caps_rendered_words_excluding_the_diagram(tmp_path, name, words, expected_exit):
    diagram = "```mermaid\nflowchart TD\n    Input --> Validation\n```"
    prose = "- " + " ".join(["offer"] * (words - 1))
    result = run_gate(tmp_path, plan_prose_doc(name, (diagram, prose)))

    assert result.returncode == expected_exit, result.stdout
    assert f"{name}: {words} words" in result.stdout.splitlines()
    if expected_exit:
        assert f"{name}: {words} words, at most 256 allowed" in result.stdout


@pytest.mark.parametrize("name", PLAN_PROSE_SECTIONS)
def test_design_word_budget_combines_prose_bullets_nested_bullets_tables_and_code(tmp_path, name):
    words = " ".join(["offer"] * 52)
    blocks = (
        words,
        f"- {words}\n  - {words}",
        f"| Contract |\n|---|\n| {words} |",
        f"```text\n{words}\n```",
    )
    result = run_gate(tmp_path, plan_prose_doc(name, blocks))

    assert result.returncode == 1, result.stdout
    assert f"{name}:" in result.stdout
    assert "words, at most 256 allowed" in result.stdout


def decision_record(summary, body):
    return f"<details>\n<summary>{summary}</summary>\n\n{body}\n\n</details>"


@pytest.mark.parametrize("words,expected_exit", [(256, 0), (257, 1)])
def test_each_collapsed_technical_decision_caps_the_summary_and_expanded_body(tmp_path, words, expected_exit):
    body = " ".join(["offer"] * (words - 2))
    decisions = (
        decision_record("Merge offers", body),
        decision_record("Retry failures", " ".join(["retry"] * 254)),
    )
    plan = plan_prose_doc() + "# Appendix\n\n" + section("Technical Decisions", *decisions)
    result = run_gate(tmp_path, plan)

    assert result.returncode == expected_exit, result.stdout
    if expected_exit:
        assert "Technical Decisions" in result.stdout
        assert "257 words, at most 256 allowed" in result.stdout


def test_ignores_appendix_subsections_named_like_to_be_design_sections(tmp_path):
    extra = "\n## Appendix\n\n### General Flow\n\n" + "\n\n".join([sentences(5)] * 5)
    result = run_gate(tmp_path, plan_prose_doc() + extra)

    assert result.returncode == 0, result.stdout
    assert "General Flow: 4 paragraphs, sentences per paragraph 4, 4, 4, 4" in result.stdout.splitlines()


EXTENDED_GLOSSARY_LINK = "See the [Extended Glossary](#extended-glossary) for additional definitions."
EXTENDED_GLOSSARY = "# Appendix\n\n## Extended Glossary\n\n- SKU identifies a product.\n"


@pytest.fixture(params=["Plan", "Spec"])
def glossary_document(request):
    def make_document(*blocks, extra=""):
        body = section("Glossary", *blocks)
        return f"# {request.param}: Merged offers\n\n{body}{extra}"

    return make_document


def test_accepts_eight_glossary_entries_without_an_extended_glossary(tmp_path, glossary_document):
    result = run_gate(tmp_path, glossary_document(*bullets(8)))

    assert result.returncode == 0, result.stdout
    assert "Glossary: 8 bullets" in result.stdout.splitlines()


def test_accepts_a_glossary_with_no_terms(tmp_path, glossary_document):
    result = run_gate(tmp_path, glossary_document("None."))

    assert result.returncode == 0, result.stdout


def test_rejects_a_ninth_glossary_entry(tmp_path, glossary_document):
    result = run_gate(tmp_path, glossary_document(*bullets(9)))

    assert result.returncode == 1, result.stdout
    assert "Glossary: 9 bullets, at most 8 allowed" in result.stdout


@pytest.mark.parametrize("marker", ["*", "+"])
def test_counts_standard_markdown_bullet_markers_towards_the_glossary_limit(tmp_path, glossary_document, marker):
    result = run_gate(tmp_path, glossary_document(*bullets(8), f"{marker} SKU identifies a product."))

    assert result.returncode == 1, result.stdout
    assert "Glossary: 9 bullets, at most 8 allowed" in result.stdout


def test_accepts_a_link_to_extra_definitions_without_counting_it_as_a_term_or_a_sentence(tmp_path, glossary_document):
    entries = (*bullets(7), f"- {sentences(4)}")
    extended = "# Appendix\n\n" + section("Extended Glossary", *bullets(9))
    result = run_gate(tmp_path, glossary_document(*entries, EXTENDED_GLOSSARY_LINK, extra=extended))

    assert result.returncode == 0, result.stdout
    assert "Glossary: 8 bullets" in result.stdout.splitlines()


@pytest.mark.parametrize(
    "extra, link",
    [
        (EXTENDED_GLOSSARY, ""),
        ("", EXTENDED_GLOSSARY_LINK),
        (EXTENDED_GLOSSARY, "See the [Extended Glossary](#other-section)."),
        ("# Appendix\n\n## Extended Glossary\n\n", EXTENDED_GLOSSARY_LINK),
        ("# Appendix\n\n" + section("Extended Glossary", "None."), EXTENDED_GLOSSARY_LINK),
        (section("Extended Glossary", BULLET) + "# Appendix\n", EXTENDED_GLOSSARY_LINK),
        ("# Appendix\n\n```markdown\n## Extended Glossary\n\n" + BULLET + "\n```\n", EXTENDED_GLOSSARY_LINK),
        (EXTENDED_GLOSSARY, "```markdown\n" + EXTENDED_GLOSSARY_LINK + "\n```"),
    ],
    ids=[
        "missing-link", "missing-section", "wrong-target", "empty-section", "placeholder-only",
        "before-appendix", "fenced-section", "fenced-link",
    ],
)
def test_rejects_extra_glossary_definitions_readers_cannot_reach_or_use(tmp_path, glossary_document, extra, link):
    result = run_gate(tmp_path, glossary_document(*bullets(8), link, extra=extra))

    assert result.returncode == 1, result.stdout
    assert "Glossary" in result.stdout


def test_rejects_a_glossary_link_followed_by_another_definition(tmp_path, glossary_document):
    result = run_gate(tmp_path, glossary_document(BULLET, EXTENDED_GLOSSARY_LINK, BULLET, extra=EXTENDED_GLOSSARY))

    assert result.returncode == 1, result.stdout
    assert "Glossary" in result.stdout


def test_should_exit_2_on_a_missing_document(tmp_path):
    result = subprocess.run(
        [sys.executable, str(CLI_SCRIPT), str(tmp_path / "absent.md")], capture_output=True, text=True
    )

    assert result.returncode == 2
    assert "absent.md" in result.stderr
