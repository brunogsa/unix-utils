import importlib
import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest


FORMATTER = Path(__file__).resolve().parents[1] / "format-human-json.py"
sys.path.insert(0, str(FORMATTER.parents[2] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli


def run_formatter(path, *options, should_spawn_process=False):
    if should_spawn_process:
        return subprocess.run(
            [sys.executable, FORMATTER, *options, path], capture_output=True, text=True,
        )
    return run_python_cli(FORMATTER, *options, path)


@pytest.mark.parametrize("width", [127, 128, 129])
def test_formats_json_at_the_character_limit_without_editing_the_input(tmp_path, width):
    path = tmp_path / "example.json"
    value = "á" * (width - len('{"x":""}'))
    compact = '{"x":"' + value + '"}'
    path.write_text(compact, encoding="utf-8")

    output = run_formatter(path, should_spawn_process=True)

    assert output.returncode == 0, output.stderr
    pretty = '{\n  "x": "' + value + '"\n}'
    assert output.stdout == (compact if width <= 128 else pretty) + "\n"
    assert path.read_text(encoding="utf-8") == compact


def test_pretty_prints_nested_structures_without_changing_token_spelling_or_order(tmp_path):
    path = tmp_path / "example.json"
    string_token = r'"\u0061 \"quoted, [x] \""'
    number_token = "1.030000000000000000003e+231"
    padded = "x" * 110
    source = '{"a":' + number_token + ',"a":[{},{"token":' + string_token + ',"pad":"' + padded + '"}]}\n'
    path.write_text(source)
    expected = (
        '{\n  "a": ' + number_token + ',\n  "a": [\n    {},\n    {\n'
        '      "token": ' + string_token + ',\n      "pad": "' + padded + '"\n'
        '    }\n  ]\n}\n'
    )

    output = run_formatter(path)
    assert output.returncode == 0, output.stderr
    assert output.stdout == expected

    path.write_text(expected)
    assert run_formatter(path, "--check").returncode == 0


@pytest.mark.parametrize("suffix", [".jsonl", ".ndjson"])
def test_line_delimited_json_files_keep_one_record_per_line(tmp_path, suffix):
    path = tmp_path / f"events{suffix}"
    long_record = '{"long":"' + ("x" * 150) + '"}'
    path.write_text('{ "first": 1 }\n' + long_record + '\n[ 1, 2 ]\n')

    output = run_formatter(path)

    assert output.returncode == 0, output.stderr
    assert output.stdout == '{"first":1}\n' + long_record + '\n[1,2]\n'
    assert [json.loads(line) for line in output.stdout.splitlines()] == [
        {"first": 1}, {"long": "x" * 150}, [1, 2],
    ]


def test_formats_mixed_jsonl_and_preserves_markdown_quotes_and_verbatim_fences(tmp_path):
    path = tmp_path / "example.md"
    short_records = ['{"a":1}', '{"b":2}']
    long_value = "x" * 150
    verbatim = (
        "> ```json\n> {\n>   \"quoted\": true\n> }\n> ```\n\n"
        "````text\n```json\n{\n  \"raw\": true\n}\n```\n````\n\n"
        "    ```json\n    {\n      \"indented code\": true\n    }\n    ```\n\n"
        "<!--\n```json\n{\n  \"template instruction\": true\n}\n```\n-->\n\n"
    )
    display_block = (
        '~~~jsonl\n' + short_records[0] + '\n{"long":"' + long_value + '"}\n' + short_records[1] + '\n~~~\n'
    )
    source = "## Events\n\n" + verbatim + display_block + "\nEnd.\n"
    path.write_text(source)
    expected_display = (
        '~~~jsonl\n' + short_records[0] + '\n~~~\n\n~~~json\n{\n  "long": "' + long_value + '"\n}\n'
        '~~~\n\n~~~jsonl\n' + short_records[1] + '\n~~~\n'
    )

    output = run_formatter(path)

    assert output.returncode == 0, output.stderr
    assert output.stdout == "## Events\n\n" + verbatim + expected_display + "\nEnd.\n"
    check = run_formatter(path, "--check")
    assert check.returncode == 1
    assert path.read_text() == source

    path.write_text(output.stdout)
    assert run_formatter(path, "--check").returncode == 0


def test_formats_a_multilevel_list_fence_at_its_existing_indentation(tmp_path):
    path = tmp_path / "example.md"
    source = (
        "- Response\n\n"
        "  - Body\n\n"
        '    ```json\n    {\n      "status": "ok"\n    }\n    ```\n\n'
        "End.\n"
    )
    path.write_bytes(source.replace("\n", "\r\n").encode())

    output = subprocess.run([sys.executable, FORMATTER, path], capture_output=True)

    assert output.returncode == 0, output.stderr
    expected = source.replace('{\n      "status": "ok"\n    }', '{"status":"ok"}').replace("\n", "\r\n")
    assert output.stdout == expected.encode()


def test_reports_malformed_json_with_its_fence_line_and_emits_no_partial_document(tmp_path):
    path = tmp_path / "example.md"
    path.write_text('Intro.\n\n```json\n{ "invalid": NaN }\n```\n')

    output = run_formatter(path, should_spawn_process=True)

    assert output.returncode == 2
    assert output.stdout == ""
    assert "line 3" in output.stderr
    assert "NaN" in output.stderr


def test_changed_lines_scope_ignores_unedited_example_fences():
    format_markdown = runpy.run_path(str(FORMATTER))["format_markdown"]
    inherited = '```json\n{ "historical": 1 }\n```\n'
    authored = '```json\n{\n  "authored": 2\n}\n```\n'

    formatted = format_markdown(inherited + "\n" + authored, changed_lines={6})

    assert formatted == inherited + '\n```json\n{"authored":2}\n```\n'


def test_check_against_an_original_validates_only_changed_json_fences(tmp_path):
    original = tmp_path / "original.md"
    draft = tmp_path / "draft.md"
    preserved = '```json\n{\n  "historical layout": "keep"\n}\n```\n'
    original.write_text(preserved)
    draft.write_text("New description.\n\n" + preserved)

    assert run_formatter(draft, "--check", should_spawn_process=True).returncode == 1
    clean = run_formatter(draft, "--check", "--against", original, should_spawn_process=True)
    assert clean.returncode == 0, clean.stderr

    draft.write_text(preserved + '\n```json\n{\n  "authored": 2\n}\n```\n')
    finding = run_formatter(draft, "--check", "--against", original)
    assert finding.returncode == 1, finding.stderr
    assert original.read_text() == preserved


def test_check_against_ignores_a_deletion_before_a_fence_and_checks_one_inside(tmp_path):
    original = tmp_path / "original.md"
    draft = tmp_path / "draft.md"
    fence = '```json\n[\n  2,\n  1\n]\n```\n'
    original.write_text("Old caption.\n\n" + fence)
    draft.write_text(fence)

    clean = run_formatter(draft, "--check", "--against", original)
    assert clean.returncode == 0, clean.stderr

    draft.write_text(fence.replace("  2,\n", ""))
    finding = run_formatter(draft, "--check", "--against", original)
    assert finding.returncode == 1, finding.stderr


def test_keeps_readable_whitespace_in_a_short_single_line(tmp_path):
    path = tmp_path / "example.json"
    source = '{ "status": "ok" }\n'
    path.write_text(source)

    output = run_formatter(path)

    assert output.returncode == 0, output.stderr
    assert output.stdout == source
