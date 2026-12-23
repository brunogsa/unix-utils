import errno
import importlib.machinery
import importlib.util
import runpy
import subprocess
import sys
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables


SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
EXTRACTOR = CHECKOUT_SCRIPTS / "extract-md-sections.py"
sys.path.insert(0, str(EXTRACTOR.parents[3] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
USAGE_FIXTURE = Path(__file__).with_name("fixtures") / "extract-md-sections-usage.txt"
TITLE = b"Revis\xc3\xa3o"
SECTION = b"## " + TITLE + b"\nline\n"
TASK_DESIGN = b"## Task Design\n\n- row one\n- row two\n"


def extract(directory, *args):
    result = run_python_cli(EXTRACTOR, *(arg.decode("utf-8") for arg in args), cwd=directory)
    return subprocess.CompletedProcess(
        result.args, result.returncode, result.stdout.encode("utf-8"), result.stderr.encode("utf-8"),
    )


def extract_process(directory, *args, utf8_mode="1", stdio_encoding="utf-8"):
    env = with_coverage_collector_variables({
        "LC_ALL": "C",
        "PYTHONCOERCECLOCALE": "0",
        "PYTHONUTF8": utf8_mode,
        "PYTHONIOENCODING": stdio_encoding,
    })
    command = [sys.executable, str(EXTRACTOR)]
    if sys.platform == "darwin" and utf8_mode == "0":
        command = [
            sys.executable,
            "-c",
            "import os, runpy, sys\n"
            "sys.argv = [sys.argv[1], *(os.fsencode(arg).decode("
            "'ascii', 'surrogateescape') for arg in sys.argv[2:])]\n"
            "runpy.run_path(sys.argv[0], run_name='__main__')\n",
            str(EXTRACTOR),
        ]
    return subprocess.run(command + list(args), cwd=directory, env=env, capture_output=True)


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(b"Here is the closing line of the last human-body section.\n", id="plain"),
        pytest.param(
            b"```bash\n# a bash comment, not a markdown heading\n"
            b'echo "still inside the fenced block"\n```\n\n'
            b"More prose after the fence, still in General Flow.\n",
            id="fenced-shell-comment",
        ),
    ],
)
def test_stops_at_the_appendix_after_retaining_the_section_body(tmp_path, body):
    section = b"## General Flow\n\n" + body
    (tmp_path / "plan.md").write_bytes(
        b"# Plan\n\n" + section + b"\n# Appendix\n\n## Task Details\n\n- appendix-only content\n"
    )

    result = extract(tmp_path, b"plan.md", b"General Flow")

    assert (result.returncode, result.stdout, result.stderr) == (0, section, b"")


@pytest.mark.parametrize(
    "fenced_body",
    [
        pytest.param(
            b"```markdown\n## Not Wanted Section\n```\n",
            id="backtick-fence",
        ),
        pytest.param(
            b"~~~markdown\n## Not Wanted Section\n~~~\n",
            id="tilde-fence",
        ),
        pytest.param(
            b"`````markdown\n````mermaid\n## Heading quoted as sample markup\n````\n`````\n",
            id="shorter-inner-fence",
        ),
        pytest.param(
            b"```\n```mermaid\n## Heading quoted as sample markup\n```\n",
            id="inner-info-string",
        ),
    ],
)
def test_retains_fenced_headings_up_to_the_next_real_section(tmp_path, fenced_body):
    section = b"## Wanted Section\n\nBody before the block.\n\n" + fenced_body
    section += b"\nBody after the block.\n"
    (tmp_path / "plan.md").write_bytes(
        b"# Plan\n\n" + section + b"\n## Not Wanted Section\n\nReal section content.\n"
    )

    result = extract(tmp_path, b"plan.md", b"Wanted Section")

    assert (result.returncode, result.stdout, result.stderr) == (0, section, b"")


def test_extracts_to_eof_without_an_appendix(tmp_path):
    (tmp_path / "plan.md").write_bytes(b"# Plan\n\n" + TASK_DESIGN)

    result = extract(tmp_path, b"plan.md", b"Task Design")

    assert (result.returncode, result.stdout, result.stderr) == (0, TASK_DESIGN, b"")


@pytest.mark.parametrize("appendix", [
    b"Interview brief", b"Original solution brief", b"Original problem brief",
])
def test_excludes_interview_sections_even_when_requested_by_name(tmp_path, appendix):
    (tmp_path / "plan.md").write_bytes(
        b"# Plan\n\n" + TASK_DESIGN
        + b"\n## " + appendix + b"\nPrivate decision\n"
        b"### Interview notes\n## Task Design\nPrivate task design\n"
        b"```mermaid\ngraph LR\nPrivate --> Decision\n```\n"
    )

    result = extract(tmp_path, b"plan.md", b"Task Design", appendix)

    assert (result.returncode, result.stdout) == (0, TASK_DESIGN)


def test_refuses_a_raw_interview_without_its_private_boundary(tmp_path):
    (tmp_path / "plan.md").write_bytes(TASK_DESIGN + b"\n# Interview brief for Private work\nPrivate reply\n")

    result = extract(tmp_path, b"plan.md", b"Task Design")

    assert (result.returncode, result.stdout) == (1, b"")
    assert b"interview" in result.stderr
    assert b"Private" not in result.stderr


def test_extracts_public_section_even_with_an_unclosed_private_fence(tmp_path):
    (tmp_path / "plan.md").write_bytes(
        TASK_DESIGN + b"\n## Interview brief\n```mermaid\nPrivate --> Decision\n"
    )

    result = extract(tmp_path, b"plan.md", b"Task Design")

    assert (result.returncode, result.stdout, result.stderr) == (0, TASK_DESIGN, b"")


@pytest.mark.parametrize("opener", [b"```", b"~~~"], ids=["backtick", "tilde"])
def test_refuses_an_unclosed_fence_without_printing_a_partial_section(tmp_path, opener):
    (tmp_path / "plan.md").write_bytes(
        b"# Plan\n\n## Wanted Section\n\nBody line one.\n\n"
        + opener + b"\nUnclosed fence content.\n"
    )

    result = extract(tmp_path, b"plan.md", b"Wanted Section")

    assert (result.returncode, result.stdout, result.stderr) == (
        1, b"", b"error: unclosed code fence opened at line 7 in plan.md\n"
    )


def test_extracts_via_the_scripts_relative_entrypoint_with_cdpath(tmp_path):
    document = tmp_path / "plan.md"
    document.write_bytes(b"# Plan\n\n" + TASK_DESIGN)

    result = subprocess.run(
        ["scripts/extract-md-sections.py", str(document), "Task Design"],
        cwd=EXTRACTOR.parent.parent,
        env=with_coverage_collector_variables({"PATH": f"{Path(sys.executable).parent}:/usr/bin:/bin", "CDPATH": ".", "LC_ALL": "C"}),
        capture_output=True,
    )

    assert (result.returncode, result.stdout, result.stderr) == (0, TASK_DESIGN, b"")


def test_extracts_from_a_literal_filename_starting_with_a_hyphen(tmp_path):
    section = b"## Wanted\nLiteral filename\n"
    (tmp_path / "-fixture.md").write_bytes(section)

    result = extract(tmp_path, b"-fixture.md", b"Wanted")

    assert (result.returncode, result.stdout, result.stderr) == (0, section, b"")


def test_reports_missing_titles_while_printing_the_matching_section(tmp_path):
    (tmp_path / "plan.md").write_bytes(b"# Plan\n\n" + TASK_DESIGN)

    result = extract(tmp_path, b"plan.md", b"Missing", b"Task Design")

    assert (result.returncode, result.stdout, result.stderr) == (
        0, TASK_DESIGN, b"warning: section not found: '## Missing'\n"
    )


def test_help_prints_the_complete_usage_on_stdout(capsysbinary):
    spec = importlib.util.spec_from_file_location("extract-md-sections", SCRIPTS / EXTRACTOR.name)
    assert spec is not None and isinstance(spec.loader, importlib.machinery.SourceFileLoader)
    code = spec.loader.get_code(spec.name)
    assert code is not None
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(EXTRACTOR)
    exec(code, vars(module))

    assert module.main(["--help"]) == 0
    output = capsysbinary.readouterr()
    assert (output.out, output.err) == (USAGE_FIXTURE.read_bytes(), b"")


def test_reports_a_missing_file_argument_with_usage(tmp_path):
    result = extract(tmp_path)

    assert (result.returncode, result.stdout, result.stderr) == (
        1, b"", b"error: missing <file> argument\n" + USAGE_FIXTURE.read_bytes()
    )


def test_reports_a_document_that_does_not_exist(tmp_path):
    result = extract(tmp_path, b"missing.md", b"Context")

    assert (result.returncode, result.stdout, result.stderr) == (
        1, b"", b"error: file not found: missing.md\n"
    )


def test_reports_a_missing_title_argument_with_usage(tmp_path):
    (tmp_path / "draft.md").write_bytes(b"## Context\nRelease overview\n")

    result = extract(tmp_path, b"draft.md")

    assert (result.returncode, result.stdout, result.stderr) == (
        1, b"", b"error: name at least one section title to extract\n" + USAGE_FIXTURE.read_bytes()
    )


def test_reports_unmatched_titles_in_request_order(tmp_path):
    (tmp_path / "draft.md").write_bytes(b"## Context\nRelease overview\n")

    result = extract(tmp_path, b"draft.md", b"context", b"Unknown")

    assert (result.returncode, result.stdout, result.stderr) == (
        2,
        b"",
        b"warning: section not found: '## context'\n"
        b"warning: section not found: '## Unknown'\n"
        b"warning: no requested section matched in draft.md\n"
        b"hint: list sections with  grep -n '^## ' \"draft.md\"\n",
    )


@pytest.mark.parametrize("suffix", [b"/", b"/."])
def test_rejects_a_directory_suffix_on_a_regular_file(tmp_path, suffix):
    (tmp_path / "fixture.md").write_bytes(SECTION)
    operand = b"fixture.md" + suffix

    result = extract(tmp_path, operand, TITLE)

    assert (result.returncode, result.stdout, result.stderr) == (
        1, b"", b"error: file not found: " + operand + b"\n"
    )


def test_reports_permission_denied_for_an_existing_document(tmp_path, monkeypatch, capsysbinary):
    (tmp_path / "draft.md").write_bytes(SECTION)
    original_open = open

    def deny_document_open(filename, *args, **kwargs):
        if filename == "draft.md":
            raise PermissionError(errno.EACCES, "Permission denied", filename)
        return original_open(filename, *args, **kwargs)

    with monkeypatch.context() as cli, pytest.raises(SystemExit) as exit_status:
        cli.chdir(tmp_path)
        cli.setattr(sys, "argv", [str(EXTRACTOR), "draft.md", "Context"])
        cli.setattr("builtins.open", deny_document_open)
        runpy.run_path(str(EXTRACTOR), run_name="__main__")

    stdout, stderr = capsysbinary.readouterr()
    assert (exit_status.value.code, stdout, stderr) == (
        1, b"", b"error: cannot read draft.md: Permission denied\n"
    )


@pytest.mark.parametrize(
    ("document", "title", "expected"),
    [
        pytest.param(b"## Topic\nlast", b"Topic", b"## Topic\nlast\n", id="missing-final-lf"),
        pytest.param(b"## Topic\nlast\n\n\n", b"Topic", b"## Topic\nlast\n", id="trailing-lf"),
        pytest.param(
            b"## Topic\r\nfirst\rsecond\r\n",
            b"Topic\r",
            b"## Topic\r\nfirst\rsecond\r\n",
            id="carriage-returns",
        ),
    ],
)
def test_preserves_lf_record_boundaries(tmp_path, document, title, expected):
    (tmp_path / "fixture.md").write_bytes(document)

    result = extract(tmp_path, b"fixture.md", title)

    assert (result.returncode, result.stdout, result.stderr) == (0, expected, b"")


def test_returns_a_zero_match_for_an_empty_document(tmp_path):
    (tmp_path / "empty.md").write_bytes(b"")

    result = extract(tmp_path, b"empty.md", b"Topic")

    assert result.returncode == 2
    assert result.stdout == b""


@pytest.mark.parametrize("utf8_mode", ["1", "0"], ids=["UTF-8 argv", "ASCII argv"])
def test_matches_utf8_title_bytes_in_either_argument_mode(tmp_path, utf8_mode):
    (tmp_path / "fixture.md").write_bytes(SECTION)

    result = extract_process(tmp_path, b"fixture.md", TITLE, utf8_mode=utf8_mode)

    assert (result.returncode, result.stdout, result.stderr) == (0, SECTION, b"")


@pytest.mark.parametrize("stdio_encoding", ["utf-8", "ascii"])
def test_preserves_filename_and_missing_title_bytes_in_diagnostics(tmp_path, stdio_encoding):
    filename = TITLE + b".md"
    (tmp_path / filename.decode("utf-8")).write_bytes(SECTION)

    result = extract_process(tmp_path, filename, TITLE + b"?", stdio_encoding=stdio_encoding)

    assert (result.returncode, result.stdout, result.stderr) == (
        2,
        b"",
        b"warning: section not found: '## " + TITLE + b"?'\n"
        b"warning: no requested section matched in " + filename + b"\n"
        b"hint: list sections with  grep -n '^## ' \"" + filename + b"\"\n",
    )


def test_displays_a_leading_hyphen_filename_as_a_relative_path_in_the_zero_match_hint(tmp_path):
    (tmp_path / "-fixture.md").write_bytes(SECTION)

    result = extract(tmp_path, b"-fixture.md", b"Missing")

    assert (result.returncode, result.stdout, result.stderr) == (
        2,
        b"",
        b"warning: section not found: '## Missing'\n"
        b"warning: no requested section matched in -fixture.md\n"
        b"hint: list sections with  grep -n '^## ' \"./-fixture.md\"\n",
    )
