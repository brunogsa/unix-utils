import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "count-doc-length.py"
sys.path.insert(0, str(SCRIPT.parent / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli


def _load_script():
    spec = importlib.util.spec_from_file_location("count_doc_length", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


count_doc_length = _load_script()


def _run(tmp_path, body):
    path = tmp_path / "doc_fixture.md"
    path.write_text(body, encoding="utf-8")
    return run_python_cli(SCRIPT, path)


def _stat(result, name):
    match = re.search(rf"^{name}: (\S+)$", result.stdout, re.MULTILINE)
    return match.group(1) if match else None


def _rendered_size(body):
    counts, _ = count_doc_length.rendered_line_words(body)
    return sum(counts), len(counts)


def test_rendered_view_should_count_prose_outside_any_collapsed_block_in_full(tmp_path):
    body = "Reviewers read this opening paragraph first.\n\nIt names the risk."

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "10"
    assert _stat(result, "core lines") == "3"
    assert _rendered_size(body) == (10, 2)


@pytest.mark.parametrize(
    "opener, closer",
    [("```", "```"), ("```python", "```"), ("~~~", "~~~"), ("~~~text", "~~~")],
)
def test_rendered_view_should_not_count_the_fence_delimiter_lines_as_words_or_lines(tmp_path, opener, closer):
    body = f"one two\n\n{opener}\ncode here\n{closer}"

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "6"
    assert _stat(result, "core lines") == "5"
    assert _rendered_size(body) == (4, 2)


def test_rendered_view_should_not_count_the_fence_delimiter_lines_of_a_fence_inside_an_opened_details_block(tmp_path):
    body = "<details open>\n<summary>Log</summary>\n\n```\ncode here\n```\n</details>"

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "8"
    assert _stat(result, "core lines") == "7"
    assert _rendered_size(body) == (3, 2)


def test_rendered_view_should_count_a_diagram_inside_an_opened_details_block_as_one_diagram_line(tmp_path):
    body = (
        "<details open>\n"
        "<summary>Flow</summary>\n\n"
        "```mermaid\n"
        "flowchart TD\n"
        "A[Start here] --> B[End]\n"
        "```\n"
        "</details>"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "12"
    assert _stat(result, "core lines") == "8"
    assert _rendered_size(body) == (16, 2)


def test_rendered_view_should_keep_a_block_collapsed_when_its_fenced_sample_quotes_a_closing_details_tag(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "<details>\n"
        "<summary>Quoted tag</summary>\n\n"
        "```\n"
        "</details>\n"
        "leaked words in the sample\n"
        "```\n"
        "Hidden line after the sample.\n"
        "</details>"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "22"
    assert _stat(result, "core lines") == "11"
    assert _rendered_size(body) == (7, 2)


def test_rendered_view_should_count_a_summary_on_the_opening_tag_line_as_the_summary_of_a_collapsed_block(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "<details><summary>Scenario</summary>\n\n"
        "Hidden body has four words.\n"
        "</details>"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "12"
    assert _stat(result, "core lines") == "6"
    assert _rendered_size(body) == (6, 2)


def test_rendered_view_should_count_a_summary_on_the_opening_tag_line_of_an_opened_block_with_its_body(tmp_path):
    body = (
        "<details open><summary>Scenario caption</summary>\n\n"
        "Body has four words.\n"
        "</details>"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "8"
    assert _stat(result, "core lines") == "4"
    assert _rendered_size(body) == (6, 2)


def test_rendered_view_should_not_count_an_html_comment_a_reader_never_sees(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "<!-- reviewer note: remove this before merge -->\n\n"
        "Visible words <!-- hidden aside --> stay."
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "20"
    assert _stat(result, "core lines") == "5"
    assert _rendered_size(body) == (8, 2)


def test_rendered_view_should_not_count_an_empty_anchor_a_reader_never_sees(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        '<a id="scenario-1"></a>\n\n'
        "Scenario one text."
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "10"
    assert _stat(result, "core lines") == "5"
    assert _rendered_size(body) == (8, 2)


def test_rendered_view_should_count_a_collapsed_block_as_the_words_of_its_summary_only(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "<details>\n"
        "<summary>Click for the long log</summary>\n\n"
        "Hidden line one has several words.\n"
        "Hidden line two has several more words.\n"
        "</details>"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "25"
    assert _stat(result, "core lines") == "8"
    assert _rendered_size(body) == (10, 2)


def test_rendered_view_should_count_an_opened_details_block_in_full(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "<details open>\n"
        "<summary>Shown log</summary>\n\n"
        "Visible line one has several words.\n"
        "Visible line two has several more words.\n"
        "</details>"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "23"
    assert _stat(result, "core lines") == "8"
    assert _rendered_size(body) == (20, 4)


def test_rendered_view_should_count_an_opened_details_block_in_full_when_other_attributes_precede_its_open_flag(
    tmp_path,
):
    body = (
        "Intro paragraph of five words.\n\n"
        "<details class=x open>\n"
        "<summary>Shown log</summary>\n\n"
        "Visible line one has several words.\n"
        "</details>"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "17"
    assert _stat(result, "core lines") == "7"
    assert _rendered_size(body) == (13, 3)


def test_rendered_view_should_count_nested_collapsed_blocks_by_the_outermost_summary_only(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "<details>\n"
        "<summary>Outer summary here</summary>\n\n"
        "Outer hidden line has words.\n"
        "<details>\n"
        "<summary>Inner summary</summary>\n"
        "Inner hidden line has words.\n"
        "</details>\n"
        "More outer hidden words.\n"
        "</details>"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "28"
    assert _stat(result, "core lines") == "12"
    assert _rendered_size(body) == (8, 2)


def test_rendered_view_should_count_a_collapsed_block_tag_shown_inside_a_code_fence_as_plain_text(
    tmp_path,
):
    body = (
        "Intro paragraph of five words.\n\n"
        "```\n"
        "<details>\n"
        "<summary>Shown in code</summary>\n"
        "</details>\n"
        "```"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "12"
    assert _stat(result, "core lines") == "7"
    assert _rendered_size(body) == (10, 4)


def test_rendered_view_should_count_a_diagram_as_its_label_words_plus_one_second_of_reading_per_node_and_edge(
    tmp_path,
):
    body = (
        "Intro paragraph of five words.\n\n"
        "```mermaid\n"
        "flowchart TD\n"
        "A[Start here] --> B[End]\n"
        "```"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "13"
    assert _stat(result, "core lines") == "6"
    assert _rendered_size(body) == (20, 2)


def test_rendered_view_should_count_a_diagram_in_a_tilde_fence_as_a_diagram(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "~~~mermaid\n"
        "flowchart TD\n"
        "A[Start here] --> B[End]\n"
        "~~~"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "13"
    assert _stat(result, "core lines") == "6"
    assert _rendered_size(body) == (20, 2)


def test_should_report_one_page_for_every_500_source_words(tmp_path):
    body = " ".join(f"word{k}" for k in range(1, 751))

    result = _run(tmp_path, body)

    assert _stat(result, "core words") == "750"
    assert _stat(result, "core pages") == "1.5"
    assert _stat(result, "total pages") == "1.5"


def test_rendered_view_should_count_an_image_as_one_line_of_its_alt_words_plus_238(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "![Flow of the review](diagrams/flow.png)"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "9"
    assert _stat(result, "core lines") == "3"
    assert _rendered_size(body) == (247, 2)


def test_rendered_view_should_count_an_image_with_empty_alt_text_as_238_words(tmp_path):
    body = "Intro paragraph of five words.\n\n![](diagrams/flow.png)"

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "6"
    assert _stat(result, "core lines") == "3"
    assert _rendered_size(body) == (243, 2)


def test_rendered_view_should_count_only_the_body_above_the_appendix_heading(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "# Appendix\n\n"
        "Raw logs that stay out of the count.\n\n"
        "Second appendix line."
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "5"
    assert _stat(result, "core lines") == "2"
    assert _stat(result, "total words") == "18"
    assert _stat(result, "total lines") == "7"
    assert _rendered_size(body) == (5, 1)


def test_rendered_view_should_count_the_whole_doc_when_it_has_no_appendix_heading(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "## Appendix notes\n\n"
        "Closing paragraph of five words."
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "13"
    assert _stat(result, "core lines") == "5"
    assert _rendered_size(body) == (13, 3)


def test_rendered_view_should_count_a_collapsed_block_with_no_summary_as_zero_words(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "<details>\n"
        "Hidden line one has several words.\n"
        "</details>"
    )

    result = _run(tmp_path, body)

    assert _stat(result, "core words") == "13"
    assert _stat(result, "core lines") == "5"
    assert _rendered_size(body) == (5, 1)


def test_should_flag_a_collapsed_block_with_no_summary_and_exit_2(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "<details>\n"
        "Hidden line one has several words.\n"
        "</details>"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 2
    assert "FLAG line 3: collapsed block has no summary" in result.stdout
    assert _stat(result, "core words") == "13"


def _collapsed_block_under(section):
    return (
        f"## {section}\n\n"
        "<details>\n"
        "<summary>Pending items</summary>\n\n"
        "Which cache applies here today?\n"
        "</details>"
    )


def test_should_count_a_collapsed_block_under_open_questions_in_full(tmp_path):
    body = _collapsed_block_under("Open Questions")
    result = _run(tmp_path, body)
    counts, _ = count_doc_length.rendered_line_words(body)

    words_of_heading = len("## Open Questions".split())
    assert _stat(result, "core words") == "12"
    assert sum(counts) == words_of_heading + 2 + 5
    assert len(counts) == 3


def test_should_flag_a_collapsed_block_under_open_questions(tmp_path):
    result = _run(tmp_path, _collapsed_block_under("Open Questions"))

    assert result.returncode == 2
    assert "FLAG line 3: collapsed block under Open Questions" in result.stdout


def test_rendered_view_should_hide_a_collapsed_block_under_a_heading_named_verification(tmp_path):
    body = _collapsed_block_under("Verification")
    result = _run(tmp_path, body)
    counts, _ = count_doc_length.rendered_line_words(body)

    assert result.returncode == 0
    assert "collapsed block under Verification" not in result.stdout
    words_of_heading_and_summary = len("## Verification".split()) + 2
    assert _stat(result, "core words") == "11"
    assert sum(counts) == words_of_heading_and_summary


def test_rendered_view_should_count_an_unclosed_collapsed_block_in_full(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "<details>\n"
        "<summary>Unclosed log</summary>\n\n"
        "Hidden line one has several words.\n"
        "Hidden line two has several more words."
    )

    result = _run(tmp_path, body)

    assert _stat(result, "core words") == "21"
    assert _stat(result, "core lines") == "7"
    assert _rendered_size(body) == (20, 4)


def test_should_flag_a_collapsed_block_that_never_closes_and_exit_2(tmp_path):
    body = (
        "Intro paragraph of five words.\n\n"
        "<details>\n"
        "<summary>Unclosed log</summary>\n"
        "Hidden line one has several words."
    )

    result = _run(tmp_path, body)

    assert result.returncode == 2
    assert "FLAG line 3: details block is never closed" in result.stdout


def test_should_exit_1_with_an_error_naming_the_path_when_the_doc_does_not_exist(tmp_path):
    missing = tmp_path / "doc_missing.md"

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(missing)],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert result.stderr == f"error: file not found: {missing}\n"
    assert result.stdout == ""


def test_should_show_only_the_summary_words_of_a_collapsed_block_in_process():
    text = "<details>\n<summary>Two words</summary>\nhidden\n</details>"

    assert count_doc_length.rendered_line_words(text) == ([2], [])


def test_should_count_an_image_as_its_alt_words_plus_one_minute_of_reading_in_process():
    assert count_doc_length.line_words("![a b](x.png)") == 240


def test_rendered_view_should_count_the_body_of_a_doc_that_ends_inside_an_open_fence(tmp_path):
    body = "intro\n\n```\ncode here"

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "4"
    assert _stat(result, "core lines") == "4"
    assert _rendered_size(body) == (3, 2)


def test_should_exit_1_with_the_usage_line_when_no_doc_is_given():
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 1
    assert result.stderr == "usage: count-doc-length.py <doc.md>\n"
    assert result.stdout == ""


def test_source_counts_include_blanks_and_fenced_or_nested_appendix_examples(tmp_path):
    body = (
        "Start\n\n"
        "<details><summary>Notes</summary>\n"
        "<details><summary>Data</summary>\n"
        "# Appendix\n"
        "</details>\n"
        "</details>\n"
        "~~~~markdown\n"
        "# Appendix\n"
        "~~~~\n"
        "# Appendix\n"
        "Last line\n\n"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core words") == "11"
    assert _stat(result, "core lines") == "10"
    assert _stat(result, "total words") == "15"
    assert _stat(result, "total lines") == "13"


def test_exact_page_limits_include_the_appendix_heading_in_the_total(tmp_path):
    result = _run(tmp_path, "word " * 3000 + "\n# Appendix\n" + "note " * 4998)

    assert result.returncode == 0
    assert _stat(result, "core words") == "3000"
    assert _stat(result, "core pages") == "6.0"
    assert _stat(result, "total words") == "8000"
    assert _stat(result, "total pages") == "16.0"


@pytest.mark.parametrize("marker", ["```", "~~~"])
def test_an_indented_fence_cannot_move_core_words_to_the_appendix(tmp_path, marker):
    example = f"  {marker}markdown\n# Appendix\n  {marker}\n"
    result = _run(tmp_path, example + "word " * 3001)

    assert result.returncode == 2
    assert _stat(result, "core lines") == "4"
    assert "OVER core: 3005 words" in result.stdout


def test_an_inline_inner_block_cannot_close_the_outer_details_block(tmp_path):
    body = (
        "<details><summary>Outer</summary><details><summary>Inner</summary></details>\n\n"
        "# Appendix\n"
        + "word " * 3001
        + "\n</details>\n# Appendix\nNotes"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 2
    assert _stat(result, "core lines") == "5"
    assert "OVER core: 3005 words" in result.stdout
    assert "FLAG" not in result.stdout


def test_inline_code_cannot_open_or_close_a_details_block(tmp_path):
    body = (
        "<details><summary>Example</summary>Use `</details>` here.\n"
        "# Appendix\n"
        "</details>\n"
        "Literal ``<details>``\n"
        "# Appendix\n"
        "Notes"
    )

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core lines") == "4"
    assert _stat(result, "total lines") == "6"


def test_an_inline_details_block_closes_before_the_appendix(tmp_path):
    body = "<details><summary>Notes</summary>Hidden words</details>\n# Appendix\nMore notes"

    result = _run(tmp_path, body)

    assert result.returncode == 0
    assert _stat(result, "core lines") == "1"
    assert _stat(result, "core words") == "2"
    assert _stat(result, "total words") == "6"


def test_a_page_break_separates_words_without_starting_a_new_source_line(tmp_path):
    result = _run(tmp_path, "Intro\fContinuation\r\n\r\nFinal line")

    assert result.returncode == 0
    assert _stat(result, "core lines") == "3"
    assert _stat(result, "core words") == "4"


def test_hidden_core_words_can_exceed_the_limit_by_one_word(tmp_path):
    body = "<details>\n<summary>Log</summary>\n" + "word " * 2998 + "\n</details>"

    result = _run(tmp_path, body)

    assert result.returncode == 2
    assert _stat(result, "core pages") == "6.002"
    assert _stat(result, "total pages") == "6.002"
    assert "OVER core: 3001 words" in result.stdout
    assert "OVER total" not in result.stdout


def test_one_extra_word_in_the_appendix_exceeds_the_total_limit_only(tmp_path):
    result = _run(tmp_path, "Intro\n# Appendix\n" + "note " * 7998)

    assert result.returncode == 2
    assert _stat(result, "total pages") == "16.002"
    assert "OVER total: 8001 words" in result.stdout
    assert "OVER core" not in result.stdout


def test_reports_both_overages_and_block_flags_together(tmp_path):
    result = _run(tmp_path, "<details>\n" + "word " * 8000)

    assert result.returncode == 2
    assert "OVER core: 8001 words" in result.stdout
    assert "OVER total: 8001 words" in result.stdout
    assert "FLAG line 1: details block is never closed" in result.stdout


def test_help_explains_both_page_limits():
    result = run_python_cli(SCRIPT, "--help")

    assert result.returncode == 0
    assert "6 core pages" in result.stdout
    assert "16 total pages" in result.stdout
