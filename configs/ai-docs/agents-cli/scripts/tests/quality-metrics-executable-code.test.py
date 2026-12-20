"""The has_no_executable_code probe on its own, with no coverage
report in the way.

It runs the TypeScript parser through node, so these cases need
`npm ci` in scripts/quality_metrics/node_tools. The answer is
yes only when certain: an unknown suffix, an unreadable file, an
empty program, a parse error or a failed parser call all answer
no.
"""

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import SCRIPTS_DIR

sys.path.insert(0, str(SCRIPTS_DIR))

from quality_metrics import executable_code
from quality_metrics.executable_code import JS_TS_SUFFIXES, NODE_TOOLS, has_no_executable_code
from quality_metrics.tools import ToolError

HAS_PARSER = shutil.which("node") is not None and (NODE_TOOLS / "node_modules" / "typescript").is_dir()

pytestmark = pytest.mark.skipif(
    not HAS_PARSER, reason="needs node and the pinned typescript from `npm ci` in quality_metrics/node_tools"
)

TYPE_ONLY_SUFFIXES = [".ts", ".mts", ".cts", ".tsx"]
RE_EXPORT_SUFFIXES = [".js", ".jsx", ".mjs", ".cjs"]

TYPE_ONLY_SOURCE = "import type { A } from './a';\nexport interface B { a: A }\nexport type C = B;\n"
RE_EXPORT_SOURCE = "import './register';\nexport * from './b';\nexport { c } from './c';\n"
EXECUTABLE_SOURCE = "export const grade = 'EF1';\n"


@pytest.fixture(autouse=True)
def isolate_executable_code_cache():
    has_no_executable_code.cache_clear()
    yield
    has_no_executable_code.cache_clear()


def probe(tmp_path, name, text):
    source = tmp_path / name
    source.write_text(text)
    return has_no_executable_code(str(source))


def test_the_suffix_lists_name_exactly_the_eight_probed_extensions():
    assert JS_TS_SUFFIXES == frozenset(TYPE_ONLY_SUFFIXES + RE_EXPORT_SUFFIXES)


class TestEverySupportedSuffix:
    @pytest.mark.parametrize("suffix", TYPE_ONLY_SUFFIXES)
    def test_should_answer_yes_for_a_type_only_file(self, tmp_path, suffix):
        assert probe(tmp_path, f"types{suffix}", TYPE_ONLY_SOURCE) is True

    @pytest.mark.parametrize("suffix", RE_EXPORT_SUFFIXES)
    def test_should_answer_yes_for_a_file_of_imports_and_re_exports(self, tmp_path, suffix):
        assert probe(tmp_path, f"barrel{suffix}", RE_EXPORT_SOURCE) is True

    @pytest.mark.parametrize("suffix", TYPE_ONLY_SUFFIXES + RE_EXPORT_SUFFIXES)
    def test_should_answer_no_for_a_file_with_a_statement_that_runs(self, tmp_path, suffix):
        assert probe(tmp_path, f"grade{suffix}", EXECUTABLE_SOURCE) is False


@pytest.mark.parametrize(("export_statement", "has_no_code"), [
    ("export type { A };", True),
    ("export { type A, type B };", True),
    ("export { type A, B };", False),
    ("export {};", False),
])
def test_should_accept_a_local_export_only_when_it_exports_types(tmp_path, export_statement, has_no_code):
    types = "interface A {}\ninterface B {}\n"

    assert probe(tmp_path, "types.ts", types + export_statement) is has_no_code


class TestUncertainFiles:
    @pytest.mark.parametrize("name", ["notes.py", "data.json", "barrel.d.txt", "Makefile"])
    def test_should_answer_no_for_a_suffix_the_probe_does_not_know(self, tmp_path, name):
        assert probe(tmp_path, name, RE_EXPORT_SOURCE) is False

    def test_should_answer_no_for_a_file_that_does_not_exist(self, tmp_path):
        assert has_no_executable_code(str(tmp_path / "missing.ts")) is False

    def test_should_accept_a_type_only_file_when_only_the_parser_can_read_it(self, tmp_path, monkeypatch):
        source = tmp_path / "contract.ts"
        source.write_text(TYPE_ONLY_SOURCE)
        open_path = Path.open

        def deny_read(path, *args, **kwargs):
            if path == source:
                raise PermissionError(str(path))
            return open_path(path, *args, **kwargs)

        monkeypatch.setattr(Path, "open", deny_read)
        assert has_no_executable_code(source) is True

    @pytest.mark.parametrize("text", ["", "\n\n", "// only a comment\n/* and a block */\n"])
    def test_should_answer_no_for_a_program_with_no_statements(self, tmp_path, text):
        assert probe(tmp_path, "empty.ts", text) is False

    @pytest.mark.parametrize("suffix", [".ts", ".js"])
    def test_should_answer_no_when_the_source_does_not_parse(self, tmp_path, suffix):
        assert probe(tmp_path, f"broken{suffix}", "export * from './a'\nexport {{ ;\n") is False

    def test_should_answer_no_when_one_statement_runs_among_type_declarations(self, tmp_path):
        assert probe(tmp_path, "mixed.ts", TYPE_ONLY_SOURCE + "init();\n") is False


class TestFailedParserCall:
    def test_should_answer_no_when_node_cannot_be_started(self, tmp_path, monkeypatch):
        def fail(command):
            raise ToolError("node: command not found")

        monkeypatch.setattr(executable_code, "run_command", fail)

        assert probe(tmp_path, "types-after-failure.ts", TYPE_ONLY_SOURCE) is False
