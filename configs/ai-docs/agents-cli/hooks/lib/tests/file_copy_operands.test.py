import importlib.util
from pathlib import Path

import pytest

LIB_PATH = Path(__file__).resolve().parent.parent / "file_copy_operands.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("file_copy_operands", LIB_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot build an import spec for {LIB_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


operands = _load_module()


class TestAtomicWrite:
    @pytest.mark.parametrize(("arguments", "target", "stdin_files", "has_typed_stdin"), [
        (["docs/verdict.md", "<", "/tmp/findings.md"], "docs/verdict.md", ["/tmp/findings.md"], False),
        (["docs/verdict.md", "</tmp/findings.md"], "docs/verdict.md", ["/tmp/findings.md"], False),
        (["0<", "/tmp/findings.md", "docs/verdict.md"], "docs/verdict.md", ["/tmp/findings.md"], False),
        (["docs/verdict.md", "<<<", "some prose"], "docs/verdict.md", [], True),
        (["docs/verdict.md", "<<EOF"], "docs/verdict.md", [], True),
        (["--force", "-", "docs/verdict.md"], "-", [], False),
        (["docs/verdict.md", "<"], "docs/verdict.md", [""], False),
        ([], None, [], False),
    ])
    def test_reads_the_target_and_where_stdin_comes_from(self, arguments, target, stdin_files, has_typed_stdin):
        assert operands.atomic_write(arguments) == (target, stdin_files, has_typed_stdin)


class TestCopyArguments:
    @pytest.mark.parametrize(("exe", "arguments", "expected"), [
        ("cp", ["a.md", "docs/"], (["a.md", "docs/"], [], None, False)),
        ("cp", ["-t", "docs", "a.md"], (["a.md"], [], "docs", False)),
        ("cp", ["-tdocs", "a.md"], (["a.md"], [], "docs", False)),
        ("cp", ["--target-directory", "docs", "a.md"], (["a.md"], [], "docs", False)),
        ("cp", ["--target-directory=docs", "a.md"], (["a.md"], [], "docs", False)),
        ("cp", ["a.md", "-t"], (["a.md"], [], None, False)),
        ("cp", ["--", "-r", "docs"], (["-r", "docs"], [], None, False)),
        ("cp", ["-", "docs"], (["-", "docs"], [], None, False)),
        ("cp", ["-S", "a.md", "docs/b.md"], (["docs/b.md"], ["a.md"], None, False)),
        ("cp", ["a.md", "docs/b.md", "-S"], (["a.md", "docs/b.md"], [], None, False)),
        ("install", ["-m", "644", "-o", "root", "-g", "wheel", "a.md", "b.md"], (["a.md", "b.md"], ["644", "root", "wheel"], None, False)),
        ("cp", ["-pR", "notes", "docs"], (["notes", "docs"], [], None, True)),
        ("cp", ["-a", "notes", "docs"], (["notes", "docs"], [], None, True)),
        ("cp", ["--recursive", "notes", "docs"], (["notes", "docs"], [], None, True)),
        ("cp", ["--archive", "notes", "docs"], (["notes", "docs"], [], None, True)),
        ("mv", ["-r", "notes", "docs"], (["notes", "docs"], [], None, False)),
        ("cp", ["-v", "--no-clobber", "a.md", "b.md"], (["a.md", "b.md"], [], None, False)),
    ])
    def test_reads_operands_flag_arguments_target_directory_and_recursion(self, exe, arguments, expected):
        assert operands.copy_arguments(exe, arguments) == expected


class TestLandedPath:
    def test_lands_a_copy_into_a_directory_under_the_source_basename(self):
        assert operands.landed_path("docs", "/tmp/notes/", True) == "docs/notes"

    def test_lands_a_copy_onto_a_file_destination_as_that_file(self):
        assert operands.landed_path("docs/b.md", "/tmp/a.md", False) == "docs/b.md"
