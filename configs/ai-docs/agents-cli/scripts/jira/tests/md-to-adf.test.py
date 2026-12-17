import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest


CONVERTER = Path(__file__).resolve().parents[1] / "md-to-adf.py"


@pytest.fixture(scope="module")
def convert():
    spec = importlib.util.spec_from_file_location("md-to-adf", CONVERTER)
    assert spec is not None and spec.loader is not None
    converter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(converter)
    return converter.md_to_adf


def paragraph(text):
    return {"type": "paragraph", "content": [{"type": "text", "text": text}]}


def list_item(text):
    return {"type": "listItem", "content": [paragraph(text)]}


def test_folds_consecutive_lines_until_a_blank_line_separates_paragraphs(convert):
    document = convert("The rollout starts on Monday.\n  The support desk has the schedule.\n\nSend the update.")

    assert document == {"type": "doc", "version": 1, "content": [
        paragraph("The rollout starts on Monday. The support desk has the schedule."),
        paragraph("Send the update."),
    ]}


@pytest.mark.parametrize(("next_line", "block"), [
    ("###### Next steps", {
        "type": "heading", "attrs": {"level": 6}, "content": [{"type": "text", "text": "Next steps"}],
    }),
    ("- Notify support", {"type": "bulletList", "content": [list_item("Notify support")]}),
    ("1. Notify support", {"type": "orderedList", "content": [list_item("Notify support")]}),
])
def test_starts_a_new_block_after_a_paragraph_without_a_blank_line(convert, next_line, block):
    document = convert(f"Deployment is ready.\n{next_line}\nRecord the result.")

    assert document["content"] == [paragraph("Deployment is ready."), block, paragraph("Record the result.")]


def test_groups_both_bullet_markers_before_starting_a_numbered_list(convert):
    document = convert("- Notify support\n  * Confirm ownership\n1. Deploy\n2. Check logs")

    assert document["content"] == [
        {"type": "bulletList", "content": [list_item("Notify support"), list_item("Confirm ownership")]},
        {"type": "orderedList", "content": [list_item("Deploy"), list_item("Check logs")]},
    ]


def test_returns_an_empty_document_for_whitespace(convert):
    assert convert("\n \t\n") == {"type": "doc", "version": 1, "content": []}


def test_standalone_command_writes_unicode_adf_from_stdin():
    result = subprocess.run(
        [sys.executable, str(CONVERTER)], input="Ship **amanhã**.\n", encoding="utf-8", capture_output=True, check=True,
    )

    assert result.stderr == ""
    assert json.loads(result.stdout) == {"type": "doc", "version": 1, "content": [{
        "type": "paragraph",
        "content": [
            {"type": "text", "text": "Ship "},
            {"type": "text", "text": "amanhã", "marks": [{"type": "strong"}]},
            {"type": "text", "text": "."},
        ],
    }]}
    assert "amanhã" in result.stdout
