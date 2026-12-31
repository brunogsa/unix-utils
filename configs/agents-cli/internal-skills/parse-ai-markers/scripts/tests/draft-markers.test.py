import runpy
from pathlib import Path


parser = runpy.run_path(str(Path(__file__).resolve().parents[1] / "parse_markers.py"), run_name="parse_markers")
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


def test_ignores_marker_on_a_line_containing_an_html_comment():
    result = parse("", "AI: hidden <!-- example -->")

    assert result == {"markers": [], "errors": []}


def test_should_resume_parsing_after_a_single_line_html_quote():
    edits = "<BLOCKQUOTE>quoted transcript</BLOCKQUOTE>\nAI!: revise conclusion"

    assert [mark["message"] for mark in parse("", edits)["markers"]] == ["revise conclusion"]


def test_should_resume_parsing_after_the_closing_tag_of_a_multiline_html_quote():
    edits = "<pre>\nLog output\nAI!: clipped output\n</PRE>\nAI?: check the conclusion"

    assert [mark["message"] for mark in parse("", edits)["markers"]] == ["check the conclusion"]


def test_should_ignore_tab_indented_code_in_a_draft():
    edits = "\tAI!: command example\nAI!: revise conclusion"

    assert [mark["message"] for mark in parse("", edits)["markers"]] == ["revise conclusion"]


def test_should_ignore_space_indented_code_outside_a_quote():
    edits = "    AI!: command example\nAI!: revise conclusion"

    assert [mark["message"] for mark in parse("", edits)["markers"]] == ["revise conclusion"]


def test_should_end_a_lazy_quote_when_a_code_fence_starts():
    edits = "> Quoted excerpt\n```\nAI!: example\n```\nAI?: check the conclusion"

    assert [mark["message"] for mark in parse("", edits)["markers"]] == ["check the conclusion"]


def test_should_preserve_the_line_and_unmodified_comment_of_a_source_marker():
    note = "  // AI?: sort order"
    result = parser["annotations"]("file", "const orders = [];\n" + note)

    assert [(mark["line"], mark["verbatim"]) for mark in result["markers"]] == [(2, note)]


def test_should_report_an_empty_instruction_in_a_source_comment():
    result = parser["annotations"]("file", "// AI!\n")

    assert result == {"markers": [], "errors": [{"line": 1, "verbatim": "// AI!"}]}


def test_should_keep_reply_question_after_quoted_html():
    verdict = "### 1. [auto-review] Intro\n> Use the plain element here.\n\n### 2. [AI?: Why?] [auto-review] Next"
    expected = {
        "markers": [
            {
                "line": 4,
                "verbatim": "[AI?: Why?]",
                "kind": "question",
                "message": "Why?",
                "authored_by": "developer",
                "severity": None,
            }
        ],
        "errors": [],
    }

    assert parser["annotations"]("verdict", verdict) == expected
    assert parser["annotations"]("verdict", verdict.replace("plain", "<code>")) == expected


def test_should_stop_reading_finding_notes_at_a_top_level_heading():
    text = "### 1. [AI!: revise] Finding\n# Supporting notes\nAI?: example\n"

    marks = parser["annotations"]("verdict", text)["markers"]

    assert [(mark["message"], mark["verbatim"]) for mark in marks] == [("revise", "[AI!: revise]")]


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


def test_should_read_the_same_marks_from_a_verdict_whose_finding_bodies_open_with_anchor_lines():
    reviewed = "3f9c2a7e1b4d6058c9e2f7a1d3b5c8e0f2a4b6d8"
    fix = "8d1e4b7a0c3f6e9b2d5a8c1f4e7b0a3d6c9f2e5b"
    text = (
        "## Findings\n\n"
        "### 1. [AI!]🔴 [Important][auto-review] Fee rate read as a fraction\n\n"
        f"**Anchor**: {reviewed} src/billing/fees.ts:42-42 RIGHT\n\n"
        "AI!: divide by 100 in the helper instead\n\n"
        f"APPLIED ({fix[:8]})\n\n"
        f"**Fix anchor**: {fix} src/billing/fees.ts:42-43 RIGHT\n\n"
        "### 2. 🟢 [Nit][refactor] Rename the fee helper\n\n"
        f"**Anchor**: {reviewed} src/billing/fees.ts:10-12 LEFT\n\n"
        "AI?: is the old name exported?\n"
    )
    result = parser["annotations"]("verdict", text)
    assert [(mark["line"], mark["kind"], mark["message"]) for mark in result["markers"]] == [
        (3, "instruction", ""),
        (7, "instruction", "divide by 100 in the helper instead"),
        (17, "question", "is the old name exported?"),
    ]
    assert result["errors"] == []
