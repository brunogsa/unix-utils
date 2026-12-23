import os
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables


SCRIPT = Path(__file__).resolve().parent.parent / "extract-mermaid-blocks.py"
USAGE = b"extract-mermaid-blocks.py <file> [<file> ...]"
GREP_PATTERN = "^[[:blank:]]*```mermaid[[:blank:]]*$"
GREP_EXAMPLE = f"LC_ALL=C grep -c '{GREP_PATTERN}' <file>".encode()
UNTERMINATED = b"warning: unterminated ```mermaid block, printed up to EOF\n"
ENVIRONMENT = with_coverage_collector_variables({"LC_ALL": "C", "PYTHONUTF8": "0"})


def _run(*args):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        capture_output=True,
        env=ENVIRONMENT,
    )
    return result.returncode, result.stdout, result.stderr


def _source(directory, name, content):
    path = directory / name
    path.write_bytes(content)
    return path


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_should_print_help_with_a_matching_opening_fence_line_count(flag):
    status, stdout, stderr = _run(flag, "unused.md")

    assert status == 0
    assert USAGE in stdout
    assert b"Count matching opening-fence lines" in stdout
    assert GREP_EXAMPLE in stdout
    assert stderr == b""


def test_should_report_missing_arguments_with_usage_on_stderr():
    status, stdout, stderr = _run()

    assert status == 1
    assert stdout == b""
    assert stderr.startswith(b"error: missing <file> argument\n")
    assert USAGE in stderr


def test_should_report_an_empty_file_operand_as_missing():
    assert _run("") == (1, b"", b"error: file not found: \n")


@pytest.mark.parametrize("invalid_name", ["missing.md", "directory.md"])
def test_should_validate_every_file_before_emitting_any_blocks(tmp_path, invalid_name):
    plan = _source(tmp_path, "Plan.md", b"```mermaid\ngraph LR\n```\n")
    (tmp_path / "directory.md").mkdir()
    invalid = tmp_path / invalid_name

    assert _run(plan, invalid) == (1, b"", b"error: file not found: " + os.fsencode(invalid) + b"\n")


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read a file whose permission bits deny reads")
def test_should_report_an_unreadable_file_without_emitting_earlier_blocks(tmp_path):
    plan = _source(tmp_path, "Plan.md", b"```mermaid\ngraph LR\n```\n")
    unreadable = _source(tmp_path, "Unreadable.md", b"")
    unreadable.chmod(0)

    assert _run(plan, unreadable) == (1, b"", b"error: cannot read file: " + os.fsencode(unreadable) + b"\n")


def test_should_preserve_fences_and_content_bytes_in_file_and_block_order(tmp_path):
    plan = _source(
        tmp_path,
        "Plan with spaces.md",
        b"# Architecture\n\t ```mermaid \t\n  Caf\xc3\xa9\xff\r\n\t``` \t\n"
        b"More prose\n```mermaid\ngraph TD\n```\n",
    )
    spec = _source(tmp_path, "Spec.md", b"```mermaid\ngraph LR\n```")

    assert _run(plan, spec) == (
        0,
        b"\t ```mermaid \t\n  Caf\xc3\xa9\xff\r\n\t``` \t\n\n"
        b"```mermaid\ngraph TD\n```\n\n```mermaid\ngraph LR\n```\n",
        b"",
    )


def test_should_keep_nonmatching_closing_fences_inside_the_block(tmp_path):
    plan = _source(
        tmp_path,
        "Plan.md",
        b"```mermaid\n````\n``` text\n```\r\n```\v\n\t```\t\nExcluded prose\n",
    )

    assert _run(plan) == (0, b"```mermaid\n````\n``` text\n```\r\n```\v\n\t```\t\n", b"")


@pytest.mark.parametrize("appendix", [
    b"Interview brief", b"Original solution brief", b"Original problem brief",
])
def test_should_emit_public_diagrams_and_exclude_private_diagrams(tmp_path, appendix):
    public_diagram = b"```mermaid\ngraph LR\nClient --> Server\n```\n"
    plan = _source(
        tmp_path, "Plan.md",
        b"## Task Design\n" + public_diagram
        + b"\n## " + appendix + b"\n### Interview notes\n## Task Design\n"
        b"```mermaid\ngraph LR\nPrivate --> Decision\n```\n",
    )

    assert _run(plan) == (0, public_diagram, b"")


def test_should_report_no_diagrams_when_only_interview_brief_contains_one(tmp_path):
    plan = _source(
        tmp_path, "Plan.md",
        b"## Task Design\nPublic scope\n\n## Interview brief\n"
        b"```mermaid\ngraph LR\nPrivate --> Decision\n```\n",
    )

    status, stdout, _ = _run(plan)

    assert (status, stdout) == (2, b"")


def test_should_emit_unterminated_blocks_per_file_with_one_aggregate_warning(tmp_path):
    plan = _source(tmp_path, "Plan.md", b"```mermaid\ngraph LR\n\n\n")
    empty = _source(tmp_path, "Empty.md", b"")
    spec = _source(tmp_path, "Spec.md", b"Prose\n```mermaid\ngraph TD\n\n\n")

    assert _run(plan, empty, spec, empty) == (
        0,
        b"```mermaid\ngraph LR\n\n\n\n```mermaid\ngraph TD\n",
        UNTERMINATED,
    )


def test_should_reject_the_whole_batch_on_indented_private_boundary(tmp_path):
    spec = _source(tmp_path, "Spec.md", b"```mermaid\ngraph LR\nPublic --> Step\n```\n")
    plan = _source(tmp_path, "Plan.md", b" ## Interview brief\n```mermaid\ngraph LR\nPrivate --> Step\n```\n")

    status, output, error = _run(spec, plan)

    assert (status, output) == (1, b"")
    assert b"interview" in error
    assert b"Private" not in error


def test_should_report_no_blocks_for_nonmatching_opening_fences(tmp_path):
    plan = _source(
        tmp_path,
        "Plan.md",
        b"````mermaid\n```mermaid-extra\n```mermaid extra\n```Mermaid\n"
        b"```mermaid\r\n\v```mermaid\n```mermaid\v\n```\n",
    )
    empty = _source(tmp_path, "Empty.md", b"")

    assert _run(plan, empty) == (
        2,
        b"",
        b"warning: no ```mermaid block found in: " + os.fsencode(plan) + b" " + os.fsencode(empty) + b"\n"
        b"hint: count matching opening-fence lines with  " + GREP_EXAMPLE + b"\n",
    )


def test_should_document_a_grep_count_that_includes_opener_shaped_content(tmp_path):
    plan = _source(
        tmp_path,
        "Plan.md",
        b"```mermaid\n\t```mermaid \t\n```mermaid-extra\n```mermaid\r\n```\n",
    )
    _, help_text, _ = _run("--help")
    result = subprocess.run(
        ["/usr/bin/grep", "-c", GREP_PATTERN, str(plan)],
        capture_output=True,
        env=ENVIRONMENT,
    )

    assert GREP_EXAMPLE in help_text
    assert (result.returncode, result.stdout, result.stderr) == (0, b"2\n", b"")
