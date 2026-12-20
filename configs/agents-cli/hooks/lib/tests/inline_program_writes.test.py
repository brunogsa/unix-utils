import importlib.util
from pathlib import Path

import pytest

LIB_PATH = Path(__file__).resolve().parent.parent / "inline_program_writes.py"
NO_PROGRAM = ([], False, False)


def _load_module():
    spec = importlib.util.spec_from_file_location("inline_program_writes", LIB_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot build an import spec for {LIB_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


programs = _load_module()


def python_writes(code):
    return programs.interpreter_write_targets("python3", ["-c", code], [])


class TestFindingTheProgram:
    @pytest.mark.parametrize(("exe", "arguments"), [
        ("python", ["-c", "open('a.md', 'w')"]),
        ("python3.12", ["-u", "-c", "open('a.md', 'w')"]),
        ("python3", ["-", "<"], ),
        ("node", ["-e", "fs.writeFileSync('a.md', '')"]),
        ("node", ["--eval", "fs.writeFileSync('a.md', '')"]),
    ])
    def test_reads_a_program_given_inline_or_as_the_single_stdin_heredoc(self, exe, arguments):
        assert programs.interpreter_write_targets(exe, arguments, ["open('a.md', 'w')"]) == (["a.md"], False, False)

    @pytest.mark.parametrize(("exe", "arguments", "stdin_bodies"), [
        ("python3", ["script.py"], []),
        ("python3", ["-m", "json.tool"], []),
        ("python3", ["-c"], []),
        ("python3", ["-"], ["open('a.md', 'w')", "open('b.md', 'w')"]),
        ("python3", [], []),
        ("ruby", ["-e", "File.write('a.md', '')"], []),
        (None, [], []),
    ])
    def test_reads_no_program_off_a_script_file_a_module_or_an_ambiguous_stdin(self, exe, arguments, stdin_bodies):
        assert programs.interpreter_write_targets(exe, arguments, stdin_bodies) == NO_PROGRAM


class TestPythonWrites:
    @pytest.mark.parametrize(("code", "paths"), [
        ("open('a.md', 'w')", ["a.md"]),
        ("open(file='a.md', mode='x')", ["a.md"]),
        ("open('a.md', 'r+')", ["a.md"]),
        ("from pathlib import Path; Path('docs') / 'a.md'; (Path('docs') / 'a.md').write_text('x')", ["docs/a.md"]),
        ("import pathlib; pathlib.PurePath('docs', 'a.md').write_bytes(b'')", ["docs/a.md"]),
        ("p = 'a.md'\nopen(p, 'a')", ["a.md"]),
    ])
    def test_reads_a_written_path_built_only_from_string_literals(self, code, paths):
        assert python_writes(code) == (paths, False, False)

    @pytest.mark.parametrize("code", [
        "open('a.md')",
        "open('a.md', 'rb')",
        "open()",
        "print('w')",
        "def broken(:",
        "open('a\x00.md', 'w')",
    ])
    def test_reads_no_write_from_a_read_a_non_open_call_or_a_program_that_does_not_parse(self, code):
        assert python_writes(code)[:2] == ([], False)

    @pytest.mark.parametrize("code", [
        "import os; open(os.path.join('a', 'b.md'), 'w')",
        "p = 'a.md'\np = 'b.md'\nopen(p, 'w')",
        "for p in ['a.md']: open(p, 'w')",
        "import pathlib; pathlib.Path(name='a.md').write_text('x')",
        "import other; other.Path('a.md').write_text('x')",
    ])
    def test_flags_a_write_whose_path_is_not_built_only_from_literals_bound_once(self, code):
        assert python_writes(code)[:2] == ([], True)

    def test_reports_a_chdir_anywhere_in_the_program(self):
        assert python_writes("import os; os.chdir('docs'); open('a.md', 'w')") == (["a.md"], False, True)


class TestNodeWrites:
    @pytest.mark.parametrize("code", [
        "fs.writeFileSync('a.md', 'x')",
        "require(\"node:fs\").appendFileSync(\"a.md\", 'x')",
        "require('fs') . writeFileSync ( 'a.md', 'x')",
    ])
    def test_reads_a_literal_path_handed_to_an_fs_write_call(self, code):
        assert programs.interpreter_write_targets("node", ["-e", code], []) == (["a.md"], False, False)

    @pytest.mark.parametrize("code", [
        "fs.writeFileSync(p, 'x')",
        "fs.writeFileSync(`${dir}/a.md`, 'x')",
        "fs.writeFileSync('a.md', 'x'); fs.appendFileSync(p, 'y')",
    ])
    def test_flags_an_fs_write_call_whose_path_is_not_a_plain_literal(self, code):
        assert programs.interpreter_write_targets("node", ["-e", code], [])[1] is True
