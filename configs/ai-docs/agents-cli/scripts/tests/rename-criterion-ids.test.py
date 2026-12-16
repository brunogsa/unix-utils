from pathlib import Path
import subprocess


SCRIPT = Path(__file__).resolve().parents[1] / "rename-criterion-ids.py"

# Built at run time so this file never holds a legacy id for a sweep to match.
LEGACY = "A" + "C"


def run(*args):
    return subprocess.run([SCRIPT, *map(str, args)], capture_output=True, text=True)


def write_document(tmp_path, text, name="spec_widget.md"):
    document = tmp_path / name
    document.write_text(text)
    return document


def test_should_list_each_legacy_id_with_file_and_line_and_change_nothing_without_write(tmp_path):
    text = f"# Widget\n\n### {LEGACY}-1: first\n\nSee {LEGACY}-2 for the rest.\n"
    document = write_document(tmp_path, text)
    result = run(document)
    assert result.returncode == 1
    assert f"{document}:3" in result.stdout
    assert f"{document}:5" in result.stdout
    assert document.read_text() == text


def test_should_rewrite_every_legacy_id_to_a_user_criterion_id_with_write_and_print_the_count(tmp_path):
    document = write_document(
        tmp_path, f"### {LEGACY}-1: first\n\nSee {LEGACY}-2 and {LEGACY}-13.\n"
    )
    result = run("--write", document)
    assert result.returncode == 0, result.stderr
    assert document.read_text() == "### UTAC-1: first\n\nSee UTAC-2 and UTAC-13.\n"
    assert f"{document}: 3" in result.stdout


def test_should_rename_a_legacy_id_inside_a_test_annotation_and_inside_a_code_fence(tmp_path):
    document = write_document(
        tmp_path,
        f'- `it("keeps the total"); // covers {LEGACY}-4`\n\n```\n{LEGACY}-5 in a fence\n```\n',
    )
    result = run("--write", document)
    assert result.returncode == 0, result.stderr
    assert document.read_text() == (
        '- `it("keeps the total"); // covers UTAC-4`\n\n```\nUTAC-5 in a fence\n```\n'
    )


def test_should_leave_an_id_that_runs_on_from_a_longer_word_unchanged(tmp_path):
    text = f"X{LEGACY}-1 and {LEGACY}-2a and U{LEGACY}-3 and {LEGACY}-4x9\n"
    document = write_document(tmp_path, text)
    result = run("--write", document)
    assert result.returncode == 0, result.stderr
    assert document.read_text() == text


def test_should_exit_0_and_change_nothing_on_a_document_with_no_legacy_id(tmp_path):
    text = "### UTAC-1: first\n\nNothing legacy here.\n"
    document = write_document(tmp_path, text)
    for args in ((document,), ("--write", document)):
        result = run(*args)
        assert result.returncode == 0, result.stderr
        assert document.read_text() == text


def test_should_exit_2_naming_a_missing_path_or_a_directory_and_write_no_file(tmp_path):
    text = f"### {LEGACY}-1: first\n"
    document = write_document(tmp_path, text)
    missing = tmp_path / "absent.md"
    directory = tmp_path / "docs"
    directory.mkdir()
    for refused in (missing, directory):
        result = run("--write", document, refused)
        assert result.returncode == 2
        assert str(refused) in result.stderr
        assert document.read_text() == text
    assert not missing.exists()
