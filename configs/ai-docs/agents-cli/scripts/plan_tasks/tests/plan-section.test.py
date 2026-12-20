import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest


READERS = Path(__file__).resolve().parents[1]
CHECKOUT_READERS = READERS.parent if READERS.name == "mutants" else READERS
DISPATCHER = CHECKOUT_READERS.parent / "read-plan-tasks.py"
READER = CHECKOUT_READERS / "plan-section.py"
TEST_ENVIRONMENT = {
    "PATH": os.pathsep.join((str(Path(sys.executable).parent), os.defpath)),
    "LC_ALL": "C",
}


@pytest.fixture
def plan_section_module(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("plan-section", READERS / READER.name)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    module.__file__ = str(READER)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", TEST_ENVIRONMENT["PATH"])
    monkeypatch.setenv("LC_ALL", TEST_ENVIRONMENT["LC_ALL"])
    return module


@pytest.fixture
def read_section_in_process(plan_section_module, capsysbinary):
    def run(*args):
        status = plan_section_module.main(list(map(str, args)))
        output = capsysbinary.readouterr()
        return status, output.out, output.err

    return run


def read_section(cwd, *args, locale="C"):
    return run_cli([DISPATCHER, "section", *args], cwd, {**TEST_ENVIRONMENT, "LC_ALL": locale})


def run_cli(command, cwd, environment):
    result = subprocess.run(
        command,
        cwd=cwd,
        env=environment,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
        timeout=5,
    )
    return result.returncode, result.stdout, result.stderr


def test_should_print_first_section_and_keep_the_earlier_of_two_trailing_dividers(
    tmp_path, read_section_in_process,
):
    plan = tmp_path / "plan.md"
    plan.write_bytes(
        b"## PR Breakdown\n\nSingle PR.\n\n---\n \t\n---\t\n \n## PR Breakdown\nSecond.\n"
    )

    assert read_section_in_process(plan, "##", "^PR Breakdown[[:space:]]*$") == (
        0, b"\nSingle PR.\n\n---\n", b""
    )


def test_should_stop_at_next_heading_at_the_same_level_and_keep_subheadings(tmp_path):
    plan = tmp_path / "plan.md"
    body = b"\nbody line\n\n### 1. First task\n\n**Depends on**: none\n"
    plan.write_bytes(b"## Task Breakdown\n" + body + b"\n## Next Section\nnot included\n")

    assert read_section(tmp_path, plan, "##", "^Task Breakdown[[:space:]]*$") == (
        0, body, b""
    )


def test_should_succeed_quietly_when_the_requested_heading_is_absent(tmp_path, read_section_in_process):
    plan = tmp_path / "plan.md"
    plan.write_bytes(b"## Some Other Section\n\nbody\n")

    assert read_section_in_process(plan, "##", "^PR Breakdown[[:space:]]*$") == (0, b"", b"")


def test_should_return_the_physical_start_line_with_the_section_body(tmp_path, plan_section_module):
    plan = tmp_path / "plan.md"
    plan.write_bytes(b"# Plan\n\n## PR Breakdown\n### PR-1\n")

    assert plan_section_module.read_plan_section_with_start(
        plan, marker="##", pattern="^PR Breakdown[[:space:]]*$"
    ) == (4, [b"### PR-1"])


def test_should_select_a_number_prefix_with_a_literal_dot_and_posix_alternation(tmp_path, read_section_in_process):
    plan = tmp_path / "plan.md"
    plan.write_bytes(
        b"### 30. Thirtieth task\nthirtieth body\n"
        b"### 3. New third task\n\nthird body\n"
        b"### 31. Other task\nother body\n"
    )

    assert read_section_in_process(plan, "###", "^(3|4)[.]") == (0, b"\nthird body\n", b"")


def installed_utf8_locale():
    locales = subprocess.run(
        ["locale", "-a"],
        env=TEST_ENVIRONMENT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=True,
        timeout=5,
    ).stdout.splitlines()
    for locale in sorted(locales):
        if locale.lower().replace("-", "").endswith(".utf8"):
            return locale
    pytest.skip("No UTF-8 locale is installed")


def awk_heading_matches(headings, pattern, locale="C"):
    return subprocess.run(
        ["awk", "-v", f"pat={pattern}", "$0 ~ pat { print NR }"],
        env={**TEST_ENVIRONMENT, "LC_ALL": locale},
        input=headings,
        capture_output=True,
        check=False,
        timeout=5,
    )


@pytest.mark.parametrize("locale_kind", ["C", "UTF-8"])
def test_should_choose_the_same_heading_as_awk_in_the_active_locale(tmp_path, locale_kind):
    locale = "C" if locale_kind == "C" else installed_utf8_locale()
    accented_title = "Équipe".encode("utf-8")
    bodies = {b"1": b"Accented title body.\n", b"2": b"ASCII title body.\n"}
    plan = tmp_path / "plan.md"
    plan.write_bytes(b"## " + accented_title + b"\n" + bodies[b"1"] + b"## Team\n" + bodies[b"2"])
    pattern = "^[[:alpha:]]+$"

    native = awk_heading_matches(accented_title + b"\nTeam\n", pattern, locale)

    assert (native.returncode, native.stderr) == (0, b"")
    first_match = native.stdout.splitlines()[0]
    assert read_section(tmp_path, plan, "##", pattern, locale=locale) == (0, bodies[first_match], b"")


def test_should_preserve_awk_failure_when_the_heading_expression_is_malformed(tmp_path):
    plan = tmp_path / "plan.md"
    plan.write_bytes(b"## PR Breakdown\nSingle PR.\n")
    pattern = "["

    native = awk_heading_matches(b"PR Breakdown\n", pattern)
    status, stdout, stderr = read_section(tmp_path, plan, "##", pattern)

    assert native.returncode != 0
    assert (status, stdout) == (native.returncode, b"")
    assert stderr


def test_should_name_awk_when_the_heading_matcher_cannot_start(tmp_path):
    plan = tmp_path / "plan.md"
    plan.write_bytes(b"## PR Breakdown\nSingle PR.\n")
    empty_bin = tmp_path / "empty-bin"
    empty_bin.mkdir()

    status, stdout, stderr = run_cli(
        [sys.executable, READER, plan.name, "##", "^PR Breakdown$"],
        tmp_path,
        {"PATH": str(empty_bin), "LC_ALL": "C"},
    )

    assert (status, stdout) == (2, b"")
    assert b"awk" in stderr


@pytest.mark.parametrize(
    "fence",
    [
        pytest.param(b"```markdown\n## Fake Boundary\n```\n", id="backticks"),
        pytest.param(b"~~~markdown\n## Fake Boundary\n~~~\n", id="tildes"),
        pytest.param(b"````markdown\n```markdown\n## Fake Boundary\n````\n", id="inner-opener"),
        pytest.param(b"````markdown\n```\n## Fake Boundary\n````\n", id="short-inner-line"),
        pytest.param(b"```\n```markdown\n## Fake Boundary\n```\n", id="info-string"),
    ],
)
def test_should_keep_same_level_headings_that_appear_inside_fenced_examples(tmp_path, fence, read_section_in_process):
    plan = tmp_path / "plan.md"
    body = b"\nbody before fence\n\n" + fence + b"\nbody after fence\n"
    plan.write_bytes(b"## Task Breakdown\n" + body + b"\n## Next Section\nnot included\n")

    assert read_section_in_process(plan, "##", "^Task Breakdown[[:space:]]*$") == (
        0, body, b""
    )


@pytest.mark.parametrize("fence", [b"```", b"~~~"], ids=["backticks", "tildes"])
def test_should_reject_unclosed_fences_with_the_original_opener_line(tmp_path, fence, read_section_in_process):
    plan = tmp_path / "plan.md"
    plan.write_bytes(b"## Open Questions\n\n" + fence + b"\nexample\n")

    assert read_section_in_process(plan, "##", "^Open Questions[[:space:]]*$") == (
        2, b"", f"error: unclosed code fence opened at line 3 in {plan}\n".encode()
    )


def test_should_accept_a_closing_fence_at_eof_without_a_final_newline(tmp_path, read_section_in_process):
    plan = tmp_path / "plan.md"
    body = b"\nNone\n\n```\nexample\n```"
    plan.write_bytes(b"## Open Questions\n" + body)

    assert read_section_in_process(plan, "##", "^Open Questions[[:space:]]*$") == (
        0, body + b"\n", b""
    )


def test_should_reject_an_unclosed_fence_after_the_selected_section_before_printing(tmp_path, read_section_in_process):
    plan = tmp_path / "plan.md"
    plan.write_bytes(b"## PR Breakdown\nSingle PR.\n## Notes\n~~~\nunclosed example\n")

    assert read_section_in_process("plan.md", "##", "^PR Breakdown$") == (
        2, b"", b"error: unclosed code fence opened at line 4 in plan.md\n"
    )


def test_should_preserve_carriage_returns_in_body_records(tmp_path, read_section_in_process):
    plan = tmp_path / "plan.md"
    plan.write_bytes(b"## PR Breakdown\r\nbody\r\n\r\n---\r\n## Notes\r\nnot included\r\n")

    assert read_section_in_process(plan, "##", "^PR Breakdown[[:space:]]*$") == (
        0, b"body\r\n", b""
    )


def test_should_treat_a_carriage_return_after_a_fence_marker_as_closing_text(tmp_path, read_section_in_process):
    plan = tmp_path / "plan.md"
    plan.write_bytes(b"## PR Breakdown\r\n```\r\nexample\r\n```\r\n")

    assert read_section_in_process("plan.md", "##", "^PR Breakdown[[:space:]]*$") == (
        2, b"", b"error: unclosed code fence opened at line 2 in plan.md\n"
    )


@pytest.mark.parametrize("filename", ["sample=plan.md", "-draft.md"])
def test_should_read_relative_filenames_with_special_prefixes(tmp_path, filename):
    plan = tmp_path / filename
    plan.write_bytes(b"## PR Breakdown\nSingle PR.\n")

    assert read_section(tmp_path, plan.name, "##", "^PR Breakdown$") == (0, b"Single PR.\n", b"")


def test_should_print_usage_without_section_arguments(tmp_path):
    status, stdout, stderr = read_section(tmp_path, "one-arg-only")

    assert (status, stdout) == (2, b"")
    assert stderr == b"usage: plan-section.py <plan-file> <marker> <heading-pattern>\n"


def test_should_explain_the_public_dispatch_command_on_help(read_section_in_process):
    status, stdout, stderr = read_section_in_process("--help")

    assert (status, stderr) == (0, b"")
    assert b"read-plan-tasks.py section <plan-file> <marker> <heading-pattern>" in stdout


def test_should_name_a_missing_plan_file_before_trying_to_match_headings(read_section_in_process):
    assert read_section_in_process("missing.md", "##", "^PR Breakdown$") == (
        2, b"", b"error: plan file not found: missing.md\n"
    )
