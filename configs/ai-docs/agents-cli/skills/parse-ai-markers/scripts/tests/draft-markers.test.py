import runpy
from pathlib import Path


parser = runpy.run_path(str(Path(__file__).resolve().parents[1] / "parse_markers.py"))
parse = parser["draft_markers"]


def test_should_parse_file_and_legacy_verdict_markers_with_original_spelling():
    annotations = parser["annotations"]
    file_marks = annotations("file", "# AI? why\n// AI! revise")["markers"]
    assert [m["kind"] for m in file_marks] == ["question", "instruction"]
    verdict = annotations("verdict", "### 2. [AI!] one\n### 3. [AI!: revise] two\n### 4. [AI:] empty")
    assert [m["message"] for m in verdict["markers"]] == ["", "revise"]
    assert verdict["errors"] == [{"line": 3, "verbatim": "[AI:]"}]


def test_should_keep_verbatim_human_marks_and_ignore_quoted_examples_and_original_instructions():
    original = "AI!: original example\nEvidence\n"
    edited = original + (
        "> AI! quoted\n    AI! indented code\n~~~\nAI: fenced\n~~~\n"
        "<!--\nAI! hidden\n-->\nAI!: original example\n"
        "AI:  minha nota\n[Important] AI? where\nAI!: revise\nAI?:\nAI!?: invalid\n"
    )
    result = parse(original, edited)
    assert [(mark["kind"], mark["verbatim"]) for mark in result["markers"]] == [
        ("note", "AI:  minha nota"), ("question", "[Important] AI? where"), ("instruction", "AI!: revise")]
    assert [error["verbatim"] for error in result["errors"]] == ["AI?:", "AI!?: invalid"]


def test_should_preserve_distinct_occurrences_and_retain_legacy_instruction():
    marks = parse("heading", "heading\nAI! remove\nAI! remove\nAI!:")["markers"]
    assert [mark["line"] for mark in marks] == [2, 3, 4]
    assert [mark["message"] for mark in marks] == ["remove", "remove", ""]


def test_should_ignore_added_html_code_and_lazy_quoted_text():
    edits = "> Quoted transcript\nAI! quoted\n\n<pre>\nAI! code\n</pre>\nAI? real"
    assert [m["message"] for m in parse("", edits)["markers"]] == ["real"]


def test_should_parse_body_marks_and_credit_generated_heading_only_on_matching_provenance():
    text = (
        "### 1. [AI!: generated] Finding\nAI?: human question\n"
        "> AI! quoted history\nAI! still quoted\n\n"
        "```\n### 5. [AI!] example\nAI: example\n```\nAI: human note\n"
        "### 2. [AI!: edited] Finding mentioning `[AI!]`\nAI!: human instruction\n"
        "## Triage marker provenance\n- 1: [AI!: generated]\n- 2: [AI!: prior]\nAI! ignore"
    )
    marks = parser["annotations"]("verdict", text)["markers"]
    assert [mark["message"] for mark in marks] == [
        "generated", "human question", "human note", "edited", "human instruction"]
    assert marks[0]["authored_by"] == "ai_judge"
    assert marks[3]["authored_by"] == "developer"
