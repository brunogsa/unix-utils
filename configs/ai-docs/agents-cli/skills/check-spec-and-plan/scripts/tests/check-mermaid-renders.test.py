"""Blackbox CLI tests for check-mermaid-renders.py.

Fixtures: a stub mmdc on PATH stands in for the renderer. It
exits 1 silently on a diagram holding SILENT, exits 1 with a
fake parse error and stack frames on a diagram holding ';', and
otherwise writes an SVG. Each case writes its document to
tmp_path and runs the checker with a private HOME and LC_ALL=C.

Usage:
  pytest scripts/tests/check-mermaid-renders.test.py
"""

import importlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

SCRIPT = Path(__file__).parent.parent / "check-mermaid-renders.py"
sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts/tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

MMDC_STUB = r"""#!/usr/bin/env bash
input="" output=""
while [ $# -gt 0 ]; do
  case "$1" in
    -i) input="$2"; shift 2 ;;
    -o) output="$2"; shift 2 ;;
    *) shift ;;
  esac
done
content=$(<"$input")
if [[ "$content" == *SILENT* ]]; then
  exit 1
fi
if [[ "$content" == *';'* ]]; then
  printf 'Error: Parse error on line 3:\n...TP: dispatch plan-writer\n---------------------^\n\nParser.parseError (file:///fake/mermaid.core.mjs:10:5)\n    at Object.parse (file:///fake/mermaid.core.mjs:20:7)\n    at render (file:///fake/cli.js:30:9)\n' >&2
  exit 1
fi
printf '<svg/>\n' > "$output"
"""

VALID_MESSAGE = "dispatch plan-writer on session briefs (spec optional, ask before Linear)"
SEMICOLON_MESSAGE = "dispatch plan-writer on session briefs (spec optional; ask before Linear)"


def two_block_doc(second_message):
    return (
        "# Doc\n\n```mermaid\ngraph TD\n  A[Start] --> B[End]\n```\n\n"
        "Prose between the diagrams.\n\n"
        f"```mermaid\nsequenceDiagram\n  participant TP\n  TP->>TP: {second_message}\n```\n"
    )


def quoted_sample(opener, inner, closer, tail=""):
    return (
        "# Doc\n\nThe skill documents its diagram block as:\n\n"
        f"{opener}\n{inner}this is not a diagram, it is sample markup\n{closer}\n{tail}"
    )


def env_for(tmp_path, path_value):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return with_coverage_collector_variables({"PATH": path_value, "LC_ALL": "C", "HOME": str(home)})


@pytest.fixture
def renderer_env(tmp_path):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "mmdc"
    stub.write_text(MMDC_STUB)
    stub.chmod(0o755)
    return env_for(tmp_path, f"{bin_dir}:{os.environ['PATH']}")


@pytest.fixture
def run(renderer_env):
    def run_script(*args):
        return subprocess.run([str(SCRIPT), *map(str, args)], capture_output=True, text=True, env=renderer_env)

    return run_script


@pytest.fixture
def run_in_process(renderer_env):
    def run_script(*args):
        return run_python_cli(SCRIPT, *args, env=renderer_env)

    return run_script


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text)
    return path


def test_should_pass_when_every_mermaid_diagram_in_the_document_renders(tmp_path, run):
    result = run(write(tmp_path, "all-valid.md", two_block_doc(VALID_MESSAGE)))
    assert result.returncode == 0
    assert "2" in result.stdout
    assert "OK:" in result.stdout


def test_should_fail_when_a_sequence_diagram_carries_a_semicolon_inside_a_message(tmp_path, run):
    result = run(write(tmp_path, "semicolon-defect.md", two_block_doc(SEMICOLON_MESSAGE)))
    assert result.returncode == 1
    assert "semicolon-defect.md:10" in result.stderr
    assert "Parse error" in result.stderr
    assert result.stdout == ""


def test_should_drop_the_renderers_stack_frames_from_a_failing_diagrams_report(tmp_path, run_in_process):
    result = run_in_process(write(tmp_path, "stack-frames.md", two_block_doc(SEMICOLON_MESSAGE)))
    assert "at Object.parse" not in result.stderr
    assert "Parser.parseError" not in result.stderr
    assert "1 of 2 mermaid diagrams" in result.stderr


def test_should_print_the_failure_summary_when_the_renderer_fails_without_any_message(tmp_path, run_in_process):
    result = run_in_process(write(tmp_path, "silent-failure.md", "# Doc\n\n```mermaid\ngraph TD\n  SILENT --> B\n```\n"))
    assert result.returncode == 1
    assert "silent-failure.md:3" in result.stderr
    assert "mermaid-fixer" in result.stderr


NO_DIAGRAM_CASES = [
    ("it_should_pass_when_the_document_holds_no_mermaid_block_at_all", "# Doc\n\nProse only, no diagram anywhere.\n"),
    (
        "it_should_ignore_a_mermaid_fence_quoted_inside_an_outer_tilde_fence",
        quoted_sample("~~~markdown", "```mermaid\n", "```\n~~~"),
    ),
    (
        "it_should_ignore_a_tilde_mermaid_fence_quoted_inside_an_outer_backtick_fence",
        quoted_sample("```markdown", "~~~mermaid\n", "~~~\n```"),
    ),
    (
        "it_should_ignore_a_mermaid_opener_quoted_inside_a_longer_backtick_fence",
        quoted_sample("````markdown", "```mermaid\n", "````", "\n## Next section\n"),
    ),
    (
        "it_should_ignore_a_mermaid_opener_after_an_inner_bare_line_inside_a_longer_backtick_fence",
        quoted_sample("````markdown", "```\n```mermaid\n", "````", "\n## Next section\n"),
    ),
    (
        "it_should_ignore_a_mermaid_opener_quoted_inside_a_longer_tilde_fence",
        quoted_sample("~~~~markdown", "~~~mermaid\n", "~~~~", "\n## Next section\n"),
    ),
    (
        "it_should_ignore_a_mermaid_line_inside_a_same_length_backtick_fence_because_it_carries_an_info_string",
        quoted_sample("```", "```mermaid\n", "```", "\n## Next section\n"),
    ),
]


@pytest.mark.parametrize("text", [c[1] for c in NO_DIAGRAM_CASES], ids=[c[0] for c in NO_DIAGRAM_CASES])
def test_should_count_no_diagrams(tmp_path, run_in_process, text):
    result = run_in_process(write(tmp_path, "doc.md", text))
    assert result.returncode == 0
    assert "no mermaid" in result.stdout


def test_should_render_a_diagram_written_with_a_tilde_fence(tmp_path, run_in_process):
    result = run_in_process(write(tmp_path, "tilde-diagram.md", "# Doc\n\n~~~mermaid\ngraph TD\n  A[Start] --> B[End]\n~~~\n"))
    assert result.returncode == 0
    assert "1" in result.stdout


def test_should_render_a_mermaid_diagram_fenced_under_a_list_item(tmp_path, run_in_process):
    text = "# Doc\n\n- Flow:\n\n  ```mermaid\n  graph TD\n    A --> B;\n  ```\n"
    result = run_in_process(write(tmp_path, "list-item.md", text))
    assert result.returncode == 1
    assert "list-item.md:5" in result.stderr


def test_should_fail_closed_when_a_fence_is_left_open_at_eof(tmp_path, run):
    result = run(write(tmp_path, "unclosed.md", "# Doc\n\n```mermaid\ngraph TD\n  A[Start] --> B[End]\n"))
    assert result.returncode == 2
    assert "line 3" in result.stderr


def test_should_report_a_usage_error_when_no_argument_is_given(run):
    result = run()
    assert result.returncode == 2
    assert "usage:" in result.stderr


def test_should_report_a_usage_error_when_a_second_argument_is_given(tmp_path, run):
    fixture = write(tmp_path, "no-diagram.md", "# Doc\n")
    assert run(fixture, fixture).returncode == 2


def test_should_report_a_usage_error_when_the_named_file_is_missing(tmp_path, run):
    assert run(tmp_path / "absent.md").returncode == 2


def test_should_report_a_usage_error_when_mmdc_is_not_installed(tmp_path):
    fixture = write(tmp_path, "no-diagram.md", "# Doc\n")
    bin_dir = tmp_path / "nommdc-bin"
    bin_dir.mkdir()
    (bin_dir / "python3").symlink_to(shutil.which("python3"))
    result = subprocess.run(
        [str(SCRIPT), str(fixture)], capture_output=True, text=True, env=env_for(tmp_path, f"{bin_dir}:/usr/bin:/bin")
    )
    assert result.returncode == 2
    assert "install.sh" in result.stderr
