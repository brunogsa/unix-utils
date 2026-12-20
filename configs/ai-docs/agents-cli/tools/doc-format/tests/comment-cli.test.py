import os
import subprocess
import sys
from pathlib import Path

import pytest


CHECKER = Path(__file__).resolve().parents[1] / "check-comment-format.py"
LONG_LINE = b"# This release description continues beyond its allowed width.\n"


def run_checker(directory, *args):
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(directory),
        "LC_ALL": "C",
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    return subprocess.run(
        [sys.executable, str(CHECKER), *args],
        cwd=directory,
        env=env,
        capture_output=True,
        timeout=10,
    )


def record_baseline(root, name, content):
    (root / name).write_bytes(content)
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(root),
        "LC_ALL": "C",
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    for args in (
        ("init", "-q"),
        ("add", "--", name),
        ("-c", "user.email=dev@example.com", "-c", "user.name=Dev",
         "commit", "-qm", "Baseline"),
    ):
        subprocess.run(["git", *args], cwd=root, env=env, check=True)


def test_later_non_utf8_file_prevents_any_repairs(tmp_path):
    first = tmp_path / "release.py"
    first.write_bytes(LONG_LINE)
    (tmp_path / "invalid.py").write_bytes(b"# caf\xe9\n")

    result = run_checker(tmp_path, "--fix", "--max-chars", "20",
                         first.name, "invalid.py")

    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr == (
        b"check-comment-format.py: cannot read invalid.py: not valid UTF-8\n"
    )
    assert first.read_bytes() == LONG_LINE


MARKDOWN_PROSE = b"# Release notes\n"


@pytest.mark.parametrize("name", ["notes.md", "notes.MD"])
@pytest.mark.parametrize("extra", [(), ("--fix",)])
def test_markdown_is_refused_as_source_code_even_with_a_language_override(
    tmp_path, name, extra
):
    (tmp_path / name).write_bytes(MARKDOWN_PROSE)

    result = run_checker(tmp_path, *extra, "--lang", "python", name)

    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr == (
        f"check-comment-format.py: Markdown is not source code: {name}\n".encode()
    )
    assert (tmp_path / name).read_bytes() == MARKDOWN_PROSE


def test_markdown_refusal_names_the_first_markdown_file_before_reading_any_file(
    tmp_path,
):
    (tmp_path / "first.py").write_bytes(LONG_LINE)
    (tmp_path / "later.md").write_bytes(MARKDOWN_PROSE)
    (tmp_path / "invalid.py").write_bytes(b"# caf\xe9\n")

    result = run_checker(tmp_path, "--fix", "first.py", "later.md", "invalid.py")

    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr == (
        b"check-comment-format.py: Markdown is not source code: later.md\n"
    )
    assert (tmp_path / "first.py").read_bytes() == LONG_LINE


def test_skip_unknown_drops_markdown_before_reading_even_with_a_language_override(
    tmp_path,
):
    (tmp_path / "notes.MD").write_bytes(MARKDOWN_PROSE + b"\xe9\n")
    (tmp_path / "release.py").write_bytes(LONG_LINE)

    result = run_checker(tmp_path, "--skip-unknown", "--lang", "python",
                         "--max-chars", "20", "notes.MD", "release.py")

    assert result.returncode == 1
    assert result.stdout == f"== release.py\nWIDTH 1:{len(LONG_LINE) - 1}\n".encode()
    assert result.stderr == b""
    assert (tmp_path / "notes.MD").read_bytes() == MARKDOWN_PROSE + b"\xe9\n"


def test_typescript_file_fails_with_a_usage_error_when_node_is_missing(tmp_path):
    (tmp_path / "note.ts").write_text("// A short note.\n")

    result = subprocess.run(
        [sys.executable, str(CHECKER), "note.ts"],
        cwd=tmp_path,
        env={"PATH": str(tmp_path), "HOME": str(tmp_path), "LC_ALL": "C"},
        capture_output=True,
        timeout=10,
    )

    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr == (
        b"check-comment-format.py: cannot start the TypeScript scanner for note.ts:"
        b" [Errno 2] No such file or directory: 'node'\n"
    )


def test_missing_later_git_scope_prevents_any_repairs(tmp_path):
    tracked = tmp_path / "project"
    tracked.mkdir()
    first = "project/release.py"
    record_baseline(tracked, "release.py", b"# Release notes.\n")
    (tmp_path / first).write_bytes(LONG_LINE)
    (tmp_path / "outside.py").write_bytes(b"# Release notes.\n")

    result = run_checker(tmp_path, "--fix", "--changed-only", "--max-chars",
                         "20", first, "outside.py")

    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr == (
        b"get-changed-lines.py: not inside a git work tree\n"
        b"check-comment-format.py: could not determine changed lines for outside.py\n"
        b"get-changed-lines.py: not inside a git work tree\n"
    )
    assert (tmp_path / first).read_bytes() == LONG_LINE


def test_changed_only_refuses_help_named_files_before_repair(tmp_path):
    name = "--help"
    record_baseline(tmp_path, name, b"# Release notes.\n")
    path = tmp_path / name
    path.write_bytes(LONG_LINE)

    result = run_checker(tmp_path, "--fix", "--changed-only", "--lang", "python",
                         "--max-chars", "20", f"./{name}")

    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr == (
        b"check-comment-format.py: could not determine changed lines for ./--help\n"
        b"Expected one line number per row.\n"
    )
    assert path.read_bytes() == LONG_LINE


def test_changed_only_reports_the_edited_line_from_its_own_repository(tmp_path):
    repo = tmp_path / "project"
    repo.mkdir()
    (repo / "notes").mkdir()
    name = "notes/release.py"
    untouched = b"# This unchanged line still exceeds that limit.\n"
    record_baseline(repo, name, untouched + b"# Issue summary.\n")
    current = untouched + LONG_LINE
    (repo / name).write_bytes(current)

    result = run_checker(tmp_path, "--changed-only", "--max-chars", "0x14",
                         f"project/{name}")

    assert result.returncode == 1
    assert result.stderr == b""
    assert result.stdout == (
        f"== project/{name}\nWIDTH 2:{len(LONG_LINE) - 1}\n".encode()
    )
    assert (repo / name).read_bytes() == current


def test_content_loss_reports_missing_backtick_span_before_prose(tmp_path):
    name = "release.py"
    record_baseline(tmp_path, name, b"# Skip staging with `--plan only`.\n")
    (tmp_path / name).write_bytes(b"# Skip with!\n")

    result = run_checker(tmp_path, "--content-loss", name)

    assert result.returncode == 1
    assert result.stderr == b""
    assert result.stdout == (
        b"== release.py\nCONTENT-LOSS `--plan only`\nCONTENT-LOSS staging\n"
    )


@pytest.mark.parametrize(
    ("option", "source"),
    [
        ("--max-chars", b"# Release notes " + b"more context " * 5 + b"\n"),
        ("--max-lines", b"# Release notes.\n" * 5),
    ],
)
def test_nonnumeric_limit_disables_its_width_or_paragraph_comparison(
    tmp_path, option, source
):
    (tmp_path / "release.py").write_bytes(source)

    result = run_checker(tmp_path, option, "oops", "release.py")

    assert (result.returncode, result.stdout, result.stderr) == (0, b"", b"")


def test_reflow_preserves_literal_dollar_ampersand_inside_backticks(tmp_path):
    path = tmp_path / "release.py"
    path.write_bytes(b"# Explain `$&` with enough words to wrap.\n")

    result = run_checker(tmp_path, "--fix", "--max-chars", "22", path.name)

    assert (result.returncode, result.stdout, result.stderr) == (0, b"", b"")
    assert path.read_bytes() == (
        b"# Explain\n# `$&` with\n# enough words to\n# wrap.\n"
    )


def test_fractional_paragraph_limit_reports_residue_without_splitting(tmp_path):
    name = "release.py"
    original = b"# Release notes.\n" * 4
    (tmp_path / name).write_bytes(original)

    result = run_checker(tmp_path, "--fix", "--max-lines", "2.5", name)

    assert result.returncode == 1
    assert result.stdout == b"== release.py\nPARAGRAPH 1-4:4\n"
    assert result.stderr == b""
    assert (tmp_path / name).read_bytes() == original


def test_fix_rewraps_over_cap_docstring_prose_and_keeps_its_bullets(tmp_path):
    name = "release.py"
    original = (
        b'def run():\n'
        b'    """Explain how the batch wrapper decides when a step may run again.\n'
        b'\n'
        b'    - bullet item kept on its own line even though it is long here.\n'
        b'    """\n'
    )
    (tmp_path / name).write_bytes(original)

    result = run_checker(tmp_path, "--fix", "--max-chars", "40", name)

    assert (result.returncode, result.stderr) == (1, b"")
    assert result.stdout == b"== release.py\nWIDTH 5:67\n"
    assert (tmp_path / name).read_bytes() == (
        b'def run():\n'
        b'    """Explain how the batch wrapper\n'
        b'    decides when a step may run again.\n'
        b'\n'
        b'    - bullet item kept on its own line even though it is long here.\n'
        b'    """\n'
    )
