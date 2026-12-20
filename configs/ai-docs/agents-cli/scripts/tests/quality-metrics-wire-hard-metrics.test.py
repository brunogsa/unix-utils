import importlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    SCRIPTS_DIR, commit_all, head_of, install_stub_tool,
    load_measure_script, make_repo, run_measure, run_measure_in_process,
)

sys.path.insert(0, str(SCRIPTS_DIR))

import pytest

declaring = importlib.import_module("quality_metrics.declaration")
measuring = importlib.import_module("quality_metrics.measuring")
type_check = importlib.import_module("quality_metrics.type_check")
unused_code = importlib.import_module("quality_metrics.unused_code")
tools = importlib.import_module("quality_metrics.tools")

DECLARATION = """\
excluded_paths: []
ignored_extensions: [.md, .json, .yaml, .toml]
per_unit: []
languages:
  python:
    extensions: [.py]
    metrics: [unused_code, type_errors]
"""

CLEAN_MODULE = "def total(items):\n    return sum(items)\n"
UNUSED_IMPORT_MODULE = "import os\n\n\n" + CLEAN_MODULE
TYPE_ERROR_MODULE = CLEAN_MODULE + '\nlimit: int = "ten"\n'
MISSING_TOOL_STUB = "#!/bin/sh\necho 'uvx: not found' >&2\nexit 127\n"


def write_declaration(tmp_path):
    path = tmp_path / "quality-metrics.yaml"
    path.write_text(DECLARATION)
    return path


def require_pyright():
    """Fail with the fix when pyright is not installed.

    Without it the measure script exits 2 with no JSON, which
    reads as a JSONDecodeError far from its cause. It fails
    rather than skips, so a missing tool never scores better
    than a red test.
    """
    pyright = type_check.NODE_TOOLS_BIN / "pyright"
    if pyright.exists():
        return
    node_tools = type_check.NODE_TOOLS_BIN.parent.parent
    pytest.fail(
        f"pyright is missing at {pyright}: run ./install.sh,"
        f" or npm ci --prefix {node_tools}"
    )


def records_of(result, key, metric):
    return [item for item in json.loads(result.stdout)[key] if item["metric"] == metric]


class TestUnusedCodeAtBatchEnd:
    def test_should_report_an_unused_import_as_an_open_violation_and_exit_1(self, tmp_path):
        require_pyright()
        repo = make_repo(tmp_path, {"cart.py": CLEAN_MODULE})
        (repo / "cart.py").write_text(UNUSED_IMPORT_MODULE)

        result = run_measure(repo, write_declaration(tmp_path), "--batch-end")

        found = records_of(result, "violations", "unused_code")
        assert result.returncode == 1
        assert [item["value"] for item in found] == [1]
        assert found[0]["findings"] == [{"line": 1, "rule": "F401", "name": "os"}]


class TestTypeErrorsAtDiff:
    def test_should_list_the_pyright_error_of_a_changed_file_and_none_for_an_unchanged_one(
        self, tmp_path
    ):
        require_pyright()
        repo = make_repo(
            tmp_path,
            {"cart.py": CLEAN_MODULE, "legacy.py": TYPE_ERROR_MODULE},
        )
        base = head_of(repo)
        (repo / "cart.py").write_text(TYPE_ERROR_MODULE)
        commit_all(repo, "add a type error")

        result = run_measure_in_process(repo, write_declaration(tmp_path), "--diff", f"{base}...HEAD")

        found = records_of(result, "violations", "type_errors")
        assert result.returncode == 1
        assert [Path(item["file"]).name for item in found] == ["cart.py"]
        error = found[0]["errors"][0]
        assert error["line"] == 4
        assert error["rule"] == "reportAssignmentType"
        assert 'Literal[\'ten\']' in error["message"]


class TestMissingTool:
    def run_main(self, repo, tmp_path, capsys, *extra):
        script = load_measure_script()
        code = script.main(
            ["--batch-end", "--declaration", str(write_declaration(tmp_path)), *extra]
        )
        return code, capsys.readouterr()

    def prepare(self, tmp_path, monkeypatch):
        repo = make_repo(tmp_path, {"cart.py": CLEAN_MODULE})
        (repo / "cart.py").write_text(UNUSED_IMPORT_MODULE)
        (tmp_path / "maps").mkdir()
        monkeypatch.chdir(repo)
        return repo

    def test_should_flag_unused_code_pessimistically_and_ask_when_ruff_is_missing(
        self, tmp_path, monkeypatch, capsys
    ):
        require_pyright()
        repo = self.prepare(tmp_path, monkeypatch)
        install_stub_tool(tmp_path, monkeypatch, "uvx", MISSING_TOOL_STUB)

        code, output = self.run_main(
            repo, tmp_path, capsys, "--session-id", "s-w1", "--map-dir", str(tmp_path / "maps")
        )

        report = json.loads(output.out)
        flagged = [item for item in report["violations"] if item["metric"] == "unused_code"]
        assert code == 1
        assert [(item["value"], item["pessimistic"]) for item in flagged] == [(1, True)]
        assert [(ask["tool"], ask["metric"]) for ask in report["asks"]] == [("ruff", "unused_code")]

    def test_should_flag_type_errors_pessimistically_and_ask_when_pyright_fails(
        self, tmp_path, monkeypatch, capsys
    ):
        repo = self.prepare(tmp_path, monkeypatch)

        def failing(tree, targets):
            raise tools.ToolError("pyright gave no JSON report")

        monkeypatch.setattr(type_check, "type_error_records", failing)
        (repo / "cart.py").write_text(CLEAN_MODULE + "# changed\n")

        code, output = self.run_main(
            repo, tmp_path, capsys, "--session-id", "s-w1", "--map-dir", str(tmp_path / "maps")
        )

        report = json.loads(output.out)
        flagged = [item for item in report["violations"] if item["metric"] == "type_errors"]
        assert code == 1
        assert [(item["value"], item["pessimistic"]) for item in flagged] == [(1, True)]
        assert ("pyright", "type_errors") in [(ask["tool"], ask["metric"]) for ask in report["asks"]]

    def test_should_exit_2_when_a_metric_tool_is_missing_and_there_is_no_tool_map(
        self, tmp_path, monkeypatch, capsys
    ):
        repo = self.prepare(tmp_path, monkeypatch)
        install_stub_tool(tmp_path, monkeypatch, "uvx", MISSING_TOOL_STUB)

        code, output = self.run_main(repo, tmp_path, capsys)

        assert code == 2
        assert output.out == ""
        assert "uvx" in output.err


TS_DECLARATION = """\
excluded_paths: []
ignored_extensions: [.md, .json, .yaml, .toml]
per_unit: []
languages:
  ts:
    extensions: [.ts]
    metrics: [type_casts]
"""

CLEAN_TS_MODULE = "export const retries = 3;\n"
TS_CAST_MODULE = CLEAN_TS_MODULE + 'export const settings = JSON.parse("{}") as object;\n'
CRASHING_ESLINT_STUB = "#!/bin/sh\necho 'Oops! Something went wrong!' >&2\nexit 2\n"


class TestTypeCastsEslintCrash:
    def test_should_flag_type_casts_pessimistically_and_ask_about_eslint_when_it_crashes(
        self, tmp_path, monkeypatch, capsys
    ):
        repo = make_repo(tmp_path, {"settings.ts": CLEAN_TS_MODULE})
        (repo / "settings.ts").write_text(TS_CAST_MODULE)
        (tmp_path / "maps").mkdir()
        declaration_path = tmp_path / "quality-metrics.yaml"
        declaration_path.write_text(TS_DECLARATION)
        stub = tmp_path / "eslint"
        stub.write_text(CRASHING_ESLINT_STUB)
        stub.chmod(0o755)
        monkeypatch.setattr(unused_code, "ESLINT", stub)
        monkeypatch.chdir(repo)

        code = load_measure_script().main([
            "--batch-end", "--declaration", str(declaration_path),
            "--session-id", "s-w1", "--map-dir", str(tmp_path / "maps"),
        ])

        report = json.loads(capsys.readouterr().out)
        flagged = [item for item in report["type_cast_candidates"] if item["metric"] == "type_casts"]
        assert code == 1
        assert [(item["value"], item["pessimistic"]) for item in flagged] == [(1, True)]
        assert ("eslint", "type_casts") in [(ask["tool"], ask["metric"]) for ask in report["asks"]]


class TestPyrightPrerequisite:
    def test_should_fail_naming_the_missing_pyright_and_both_ways_to_install_it(
        self, tmp_path, monkeypatch
    ):
        node_tools = tmp_path / "node_tools"
        monkeypatch.setattr(type_check, "NODE_TOOLS_BIN", node_tools / "node_modules/.bin")

        with pytest.raises(pytest.fail.Exception) as failure:
            require_pyright()

        message = str(failure.value)
        assert str(node_tools / "node_modules/.bin/pyright") in message
        assert "./install.sh" in message
        assert f"npm ci --prefix {node_tools}" in message


class TestBaseSidePass:
    @pytest.mark.parametrize("source_only", [False, True])
    def test_should_only_resolve_crap_in_a_full_review_and_read_python_nesting_in_both_modes(
        self, tmp_path, monkeypatch, source_only
    ):
        nested = "def dropped(value):\n" + "".join(
            f"{'    ' * depth}if value:\n" for depth in range(1, 6)
        ) + "                        return 1\n"
        branches = "".join(
            f"    if value == {option}:\n        return {option}\n" for option in range(30)
        )
        source = nested + "\ndef branchy(value):\n" + branches + "    return 0\n"
        repo = make_repo(tmp_path, {"src/cart.py": source})
        (repo / "src/cart.py").unlink()
        commit_all(repo, "remove the legacy functions")
        declaration = declaring.load_declaration(SCRIPTS_DIR / "quality-metrics.yaml")
        monkeypatch.chdir(repo)

        resolved = measuring.resolved_since(
            declaration, declaring.BATCH_END_MODE, "HEAD~1...HEAD", source_only=source_only,
        )

        scores = {
            (item["file"], item["function"], item["metric"]): item["value"]
            for item in resolved
        }
        assert scores[("src/cart.py", "dropped", "nesting")] == 5
        assert ("src/cart.py", "branchy", "nesting") not in scores
        expected_crap = {} if source_only else {("src/cart.py", "branchy", "crap"): 31}
        assert {key: value for key, value in scores.items() if key[2] == "crap"} == expected_crap

    def test_should_skip_unused_code_and_type_errors_when_measuring_a_base_side_copy(
        self, tmp_path
    ):
        copy_path = tmp_path / "cart.py"
        copy_path.write_text(UNUSED_IMPORT_MODULE + 'limit: int = "ten"\n')
        declaration = declaring.load_declaration(write_declaration(tmp_path))
        setup = measuring.MeasureSetup(declaration, "batch-end", None, None)

        found = measuring._measure_at_base(setup, None, copy_path, "cart.py")

        assert found == []
