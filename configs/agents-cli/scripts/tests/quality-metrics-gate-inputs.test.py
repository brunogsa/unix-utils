import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    commit_all, coverage_records_of, generous_policy, head_of, install_stub_tool, make_repo, measure_report,
)

from quality_metrics import gate_inputs
from quality_metrics.collection import CoverageRun
from quality_metrics.python_test_selection import checkout_scripts_dir
from quality_metrics.sourcing import lazy_tool_map_for
from quality_metrics.tool_map import DETECTOR_RULES_PATH, load_detector_rules
from quality_metrics.touched import Target

FEEDBACK_EXIT = 2
HOOK = checkout_scripts_dir().parent / "hooks" / "check-lint-suppressions.py"


def report_target(repo):
    return Target(repo / "src/report.ts", "ts", None, repo_path="src/report.ts")


def jest_coverage_run(repo, map_dir, base_ref):
    """A coverage run whose tool map lists the repo's jest
    config."""
    tool_map = lazy_tool_map_for(
        repo, load_detector_rules(DETECTOR_RULES_PATH), "session-5a2f8c", map_dir, base_ref=base_ref
    )
    return CoverageRun(repo, tool_map, base_ref=base_ref, policy=generous_policy())

# Records its arguments and the config text it was handed, then
# writes an empty lcov report where jest was told to.
JEST_RECORDING_STUB = """#!/bin/bash
: > "$ARGS_LOG"
for argument in "$@"; do
  echo "$argument" >> "$ARGS_LOG"
  case "$argument" in
    --coverageDirectory=*) report_dir="${argument#--coverageDirectory=}";;
  esac
  if [ "$previous" = "--config" ]; then cp "$argument" "$CONFIG_COPY_LOG"; fi
  previous="$argument"
done
: > "$report_dir/lcov.info"
"""

# Loads the config it was handed with node, as jest does, then
# writes an empty lcov report where told.
JEST_CONFIG_LOADING_STUB = """#!/bin/bash
for argument in "$@"; do
  case "$argument" in
    --coverageDirectory=*) report_dir="${argument#--coverageDirectory=}";;
  esac
  if [ "$previous" = "--config" ]; then
    node -e 'require(process.argv[1])' "$argument" || exit 1
  fi
  previous="$argument"
done
: > "$report_dir/lcov.info"
"""

DECLARATION_TEXT = """\
excluded_paths: []
ignored_extensions: [.md]
per_unit: []
languages:
  ts:
    extensions: [.ts]
    metrics: [size]
  js:
    extensions: [.js]
    metrics: [size]
"""

PARSE_SOURCE = "export function parse(text: string): number {\n  return text.length;\n}\n"
PARSE_SOURCE_WITH_ISTANBUL_IGNORE = (
    "/* istanbul ignore next */\n" + PARSE_SOURCE
)

JEST_CONFIG_WITHOUT_EXCLUDES = (
    "module.exports = {\n  collectCoverageFrom: ['src/**/*.ts'],\n};\n"
)
JEST_CONFIG_EXCLUDING_REPORT = (
    "module.exports = {\n"
    "  collectCoverageFrom: ['src/**/*.ts'],\n"
    "  coveragePathIgnorePatterns: ['src/report.ts'],\n"
    "};\n"
)
JEST_CONFIG_IGNORING_SPEC_FILES = (
    "module.exports = {\n"
    "  coveragePathIgnorePatterns: ['\\\\.(spec|test)\\\\.[jt]s$'],\n"
    "};\n"
)
JEST_CONFIG_IGNORING_SPEC_FILES_AND_REPORT = (
    "module.exports = {\n"
    "  coveragePathIgnorePatterns: ['\\\\.(spec|test)\\\\.[jt]s$', 'src/report.ts'],\n"
    "};\n"
)
JEST_CONFIG_COLLECTING_FROM_SRC_FILES = (
    "module.exports = {\n  collectCoverageFrom: ['src/[a-z]*.ts'],\n};\n"
)
JEST_CONFIG_COLLECTING_WITHOUT_REPORT = (
    "module.exports = {\n"
    "  collectCoverageFrom: ['src/[a-z]*.ts', '!src/report.ts'],\n"
    "};\n"
)
JEST_CONFIG_COLLECTING_FROM_ALL_SRC = (
    "module.exports = {\n  collectCoverageFrom: ['src/**'],\n};\n"
)
JEST_CONFIG_COLLECTING_FROM_SRC_CORE = (
    "module.exports = {\n  collectCoverageFrom: ['src/core/**'],\n};\n"
)
REPORT_SOURCE = "export function render(rows: string[]): string {\n  return rows.join('\\n');\n}\n"


# The declaration is committed beside the code it judges, so
# its own extension is ignored rather than asked about.
COMMITTED_DECLARATION_NAME = "quality-metrics.yaml"
COMMITTED_DECLARATION = DECLARATION_TEXT.replace(
    "ignored_extensions: [.md]", "ignored_extensions: [.md, .yaml]"
).replace("metrics: [size]\n  js:", "metrics: [size, parameters]\n  js:")
DECLARATION_WITHOUT_TS_SIZE = COMMITTED_DECLARATION.replace(
    "metrics: [size, parameters]", "metrics: [parameters]"
)
DECLARATION_EXCLUDING_SRC = COMMITTED_DECLARATION.replace(
    "excluded_paths: []", "excluded_paths: [src/]"
)


def size_records_of(report, file_name):
    return [
        record for record in report["measurements"]
        if record["metric"] == "size" and record["file"].endswith(file_name)
    ]


def write_declaration(tmp_path):
    path = tmp_path / COMMITTED_DECLARATION_NAME
    path.write_text(DECLARATION_TEXT)
    return path


def run_hook_on_added_line(file_path, added_line):
    payload = {
        "hook_event_name": "PostToolUse",
        "tool_name": "Edit",
        "tool_input": {
            "file_path": file_path,
            "old_string": "value = 1\n",
            "new_string": added_line + "value = 1\n",
        },
        "tool_response": {"filePath": file_path},
    }
    return subprocess.run(
        [sys.executable, str(HOOK)], input=json.dumps(payload),
        capture_output=True, text=True, timeout=30,
    )


class TestCornerCases:
    @pytest.mark.parametrize("added_line, token", [
        ("x = 1  # pragma: no cover", "pragma: no cover"),
        ("/* istanbul ignore next */", "istanbul ignore"),
        ("/* c8 ignore next */", "c8 ignore"),
        ("// jscpd:ignore-start", "jscpd:ignore"),
    ])
    def test_should_block_pragma_no_cover_istanbul_ignore_c8_ignore_and_jscpd_ignore_comments_at_edit_time(
        self, added_line, token
    ):
        result = run_hook_on_added_line("/repo/src/parse.ts", added_line)

        assert result.returncode == FEEDBACK_EXIT
        assert token in result.stderr


class TestFailureScenarios:
    def test_should_list_a_changed_limit_as_a_violation_and_keep_measuring_with_the_committed_limit(
        self, tmp_path
    ):
        repo = make_repo(tmp_path, {
            COMMITTED_DECLARATION_NAME: COMMITTED_DECLARATION,
            "src/parse.ts": PARSE_SOURCE,
        })
        base = head_of(repo)
        (repo / COMMITTED_DECLARATION_NAME).write_text(DECLARATION_EXCLUDING_SRC)
        (repo / "src/parse.ts").write_text(PARSE_SOURCE + "\n// edited\n")
        commit_all(repo, "exclude src from measuring")

        report = measure_report(
            repo, repo / COMMITTED_DECLARATION_NAME, "--diff", f"{base}...HEAD"
        )

        assert report["gate_input_violations"] == [
            {"kind": "declaration_change", "file": COMMITTED_DECLARATION_NAME,
             "value": "excluded_paths"}
        ]
        assert len(size_records_of(report, "src/parse.ts")) == 1

    def test_should_list_an_uncommitted_opt_out_as_a_violation_and_keep_measuring_with_the_committed_entry(
        self, tmp_path
    ):
        repo = make_repo(tmp_path, {
            COMMITTED_DECLARATION_NAME: COMMITTED_DECLARATION,
            "src/parse.ts": PARSE_SOURCE,
        })
        (repo / COMMITTED_DECLARATION_NAME).write_text(DECLARATION_WITHOUT_TS_SIZE)
        (repo / "src/parse.ts").write_text(PARSE_SOURCE + "\n// edited\n")

        report = measure_report(repo, repo / COMMITTED_DECLARATION_NAME)

        assert report["gate_input_violations"] == [
            {"kind": "opt_out", "file": COMMITTED_DECLARATION_NAME, "value": "ts.size"}
        ]
        assert len(size_records_of(report, "src/parse.ts")) == 1


class TestRunFromASubdirectory:
    def test_should_not_list_a_committed_jest_exclude_as_a_violation_when_run_from_a_package_subdirectory(
        self, tmp_path
    ):
        repo = make_repo(tmp_path, {
            "mono/pkg/jest.config.js": JEST_CONFIG_EXCLUDING_REPORT,
            "mono/pkg/src/report.ts": REPORT_SOURCE,
        })

        report = measure_report(repo / "mono/pkg", write_declaration(tmp_path))

        assert report["gate_input_violations"] == []


class TestJestListsWithCharacterClasses:
    def test_should_list_a_coverage_path_ignore_added_after_an_entry_holding_a_character_class(
        self, tmp_path
    ):
        repo = make_repo(tmp_path, {
            "jest.config.js": JEST_CONFIG_IGNORING_SPEC_FILES,
            "src/report.ts": REPORT_SOURCE,
        })
        (repo / "jest.config.js").write_text(JEST_CONFIG_IGNORING_SPEC_FILES_AND_REPORT)

        report = measure_report(repo, write_declaration(tmp_path))

        assert report["gate_input_violations"] == [
            {"kind": "coverage_exclude", "file": "jest.config.js", "value": "src/report.ts"}
        ]

    def test_should_list_a_negated_collect_glob_added_after_a_glob_holding_a_character_class(
        self, tmp_path
    ):
        repo = make_repo(tmp_path, {
            "jest.config.js": JEST_CONFIG_COLLECTING_FROM_SRC_FILES,
            "src/report.ts": REPORT_SOURCE,
        })
        (repo / "jest.config.js").write_text(JEST_CONFIG_COLLECTING_WITHOUT_REPORT)

        report = measure_report(repo, write_declaration(tmp_path))

        assert report["gate_input_violations"] == [
            {"kind": "coverage_exclude", "file": "jest.config.js", "value": "!src/report.ts"}
        ]


class TestNarrowedCollectGlob:
    def test_should_list_a_positive_collect_glob_narrowed_from_src_to_src_core_like_an_added_negated_entry(
        self, tmp_path
    ):
        repo = make_repo(tmp_path, {
            "jest.config.js": JEST_CONFIG_COLLECTING_FROM_ALL_SRC,
            "src/report.ts": REPORT_SOURCE,
        })
        (repo / "jest.config.js").write_text(JEST_CONFIG_COLLECTING_FROM_SRC_CORE)

        report = measure_report(repo, write_declaration(tmp_path))

        assert report["gate_input_violations"] == [
            {"kind": "coverage_exclude", "file": "jest.config.js", "value": "src/**"}
        ]


class TestDeclarationOutsideTheMeasuredRepo:
    def test_should_list_an_uncommitted_opt_out_in_a_declaration_kept_in_another_repo_and_keep_measuring_with_its_committed_entry(
        self, tmp_path
    ):
        measured_repo = make_repo(tmp_path, {"src/parse.ts": PARSE_SOURCE})
        (measured_repo / "src/parse.ts").write_text(PARSE_SOURCE + "\n// edited\n")
        global_dir = tmp_path / "global-config"
        global_dir.mkdir()
        global_repo = make_repo(global_dir, {COMMITTED_DECLARATION_NAME: COMMITTED_DECLARATION})
        declaration = global_repo / COMMITTED_DECLARATION_NAME
        declaration.write_text(DECLARATION_WITHOUT_TS_SIZE)

        report = measure_report(measured_repo, declaration)

        assert report["gate_input_violations"] == [
            {"kind": "opt_out", "file": str(declaration.resolve()), "value": "ts.size"}
        ]
        assert len(size_records_of(report, "src/parse.ts")) == 1


class TestHappyPath:
    def test_should_pass_the_base_ref_config_to_a_repo_tool_through_its_config_flag_as_in_jest_config_tmp_jest_config_js(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, {
            "jest.config.js": JEST_CONFIG_WITHOUT_EXCLUDES,
            "src/report.ts": REPORT_SOURCE,
        })
        base = head_of(repo)
        (repo / "jest.config.js").write_text(JEST_CONFIG_EXCLUDING_REPORT)
        args_log, config_copy_log = tmp_path / "args.log", tmp_path / "config-copy.js"
        monkeypatch.setenv("ARGS_LOG", str(args_log))
        monkeypatch.setenv("CONFIG_COPY_LOG", str(config_copy_log))
        install_stub_tool(tmp_path, monkeypatch, "jest", JEST_RECORDING_STUB)
        coverage_run = jest_coverage_run(repo, tmp_path, base)

        coverage_records_of(tmp_path, report_target(repo), coverage_run)

        arguments = args_log.read_text().splitlines()
        config_path = arguments[arguments.index("--config") + 1]
        assert Path(config_path).name == "jest.config.js"
        assert Path(config_path).parent != repo
        assert f"--rootDir={repo}" in arguments
        assert config_copy_log.read_text() == JEST_CONFIG_WITHOUT_EXCLUDES

    def test_should_load_a_base_ref_config_that_requires_a_preset_from_the_repo_node_modules(
        self, tmp_path, monkeypatch
    ):
        assert shutil.which("node") is not None, "node must be on PATH; install.sh installs it"
        repo = make_repo(tmp_path, {
            "jest.config.js": 'module.exports = require("fakepreset");\n',
            "src/report.ts": REPORT_SOURCE,
        })
        base = head_of(repo)
        preset_dir = repo / "node_modules" / "fakepreset"
        preset_dir.mkdir(parents=True)
        (preset_dir / "index.js").write_text("module.exports = { collectCoverage: true };\n")
        install_stub_tool(tmp_path, monkeypatch, "jest", JEST_CONFIG_LOADING_STUB)
        coverage_run = jest_coverage_run(repo, tmp_path, base)

        coverage_records_of(tmp_path, report_target(repo), coverage_run)

        assert coverage_run.sources[0]["exit_class"] == "passed"

    def test_should_list_an_added_istanbul_ignore_comment_as_a_violation(self, tmp_path):
        repo = make_repo(tmp_path, {"src/parse.ts": PARSE_SOURCE})
        base = head_of(repo)
        (repo / "src/parse.ts").write_text(PARSE_SOURCE_WITH_ISTANBUL_IGNORE)
        commit_all(repo, "ignore a branch")

        report = measure_report(repo, write_declaration(tmp_path), "--diff", f"{base}...HEAD")

        assert report["gate_input_violations"] == [
            {"kind": "suppression", "file": "src/parse.ts", "value": "istanbul ignore"}
        ]

    def test_should_list_a_suppression_in_a_new_uncommitted_file_as_a_violation(self, tmp_path):
        repo = make_repo(tmp_path, {"src/parse.ts": PARSE_SOURCE})
        (repo / "src/new.ts").write_text("// eslint-disable-next-line\nexport {};\n")

        report = measure_report(repo, write_declaration(tmp_path))

        assert report["gate_input_violations"] == [
            {"kind": "suppression", "file": "src/new.ts", "value": "eslint-disable-next-line"}
        ]

    def test_should_list_a_coverage_exclude_the_branch_adds_as_a_violation_and_measure_with_the_base_ref_excludes(
        self, tmp_path
    ):
        repo = make_repo(tmp_path, {
            "jest.config.js": JEST_CONFIG_WITHOUT_EXCLUDES,
            "src/report.ts": REPORT_SOURCE,
        })
        base = head_of(repo)
        (repo / "jest.config.js").write_text(JEST_CONFIG_EXCLUDING_REPORT)
        commit_all(repo, "exclude the report from coverage")
        measured_with = tmp_path / "base-ref-inputs"
        measured_with.mkdir()

        report = measure_report(repo, write_declaration(tmp_path), "--diff", f"{base}...HEAD")
        gate_inputs.write_base_ref_configs(repo, base, measured_with)

        assert report["gate_input_violations"] == [
            {"kind": "coverage_exclude", "file": "jest.config.js", "value": "src/report.ts"}
        ]
        assert (measured_with / "jest.config.js").read_text() == JEST_CONFIG_WITHOUT_EXCLUDES

    def test_reports_an_exclusion_in_a_new_config_when_git_cannot_list_the_commit(self, tmp_path, monkeypatch):
        repo = make_repo(tmp_path, {"src/report.ts": REPORT_SOURCE})
        base = head_of(repo)
        (repo / "jest.config.js").write_text(JEST_CONFIG_EXCLUDING_REPORT)
        commit_all(repo, "exclude the report in a new config")
        run = gate_inputs.run_command

        def fail_listing(command, **kwargs):
            if command[:2] == ["git", "ls-tree"]:
                return subprocess.CompletedProcess(command, 1, "", "cannot list tree")
            return run(command, **kwargs)

        monkeypatch.setattr(gate_inputs, "run_command", fail_listing)
        assert gate_inputs.added_coverage_excludes(repo, base, "HEAD") == [
            {"kind": "coverage_exclude", "file": "jest.config.js", "value": "src/report.ts"}
        ]


class TestBaseCoverageConfig:
    @pytest.mark.parametrize(
        "configs, expected_name, expected_text",
        [
            ({".coveragerc": "[run]\nbranch = True\n", "setup.cfg": "[coverage:run]\nbranch = False\n"},
             ".coveragerc", "[run]\nbranch = True\n"),
            ({"setup.cfg": "[metadata]\nname = example\n", "tox.ini": "[coverage:run]\nbranch = True\n"},
             "tox.ini", "[coverage:run]\nbranch = True\n"),
            ({"setup.cfg": "[coverage:run]\nbranch = True\n", "tox.ini": "[coverage:run]\nbranch = False\n"},
             "setup.cfg", "[coverage:run]\nbranch = True\n"),
            ({"pyproject.toml": "[tool.coverage.run]\nbranch = true\n"},
             "pyproject.toml", "[tool.coverage.run]\nbranch = true\n"),
            ({"setup.cfg": "[metadata]\nname = example\n"}, ".coveragerc", ""),
        ],
        ids=["coveragerc-first", "skip-unrelated-setup", "setup-before-tox", "toml", "no-coverage-config"],
    )
    def test_should_copy_the_first_coverage_config_in_precedence_order_from_the_base_commit(
        self, tmp_path, configs, expected_name, expected_text
    ):
        repo = make_repo(tmp_path, configs)
        base = head_of(repo)
        for name in {*configs, ".coveragerc"}:
            (repo / name).write_text("[run]\nomit = *\n")
        destination = tmp_path / "base-configs"
        destination.mkdir()

        copied = gate_inputs.write_base_ref_coverage_config(repo, base, destination)

        assert copied == destination / expected_name
        assert copied.read_text() == expected_text


class TestBaseWorkspaceJestConfig:
    def test_should_copy_the_committed_workspace_config_beside_its_original(self, tmp_path):
        repo = make_repo(tmp_path, {"packages/app/jest.config.js": JEST_CONFIG_WITHOUT_EXCLUDES})
        base = head_of(repo)
        config = repo / "packages/app/jest.config.js"
        config.write_text(JEST_CONFIG_EXCLUDING_REPORT)

        copied = gate_inputs.write_base_ref_workspace_config(repo, base, "packages/app")

        assert copied is not None
        assert copied.parent == config.parent
        assert copied != config
        assert copied.read_text() == JEST_CONFIG_WITHOUT_EXCLUDES

    def test_should_return_no_workspace_config_when_it_was_added_after_the_base_commit(self, tmp_path):
        repo = make_repo(tmp_path, {"packages/app/src/report.ts": REPORT_SOURCE})
        base = head_of(repo)
        (repo / "packages/app/jest.config.js").write_text(JEST_CONFIG_EXCLUDING_REPORT)

        assert gate_inputs.write_base_ref_workspace_config(repo, base, "packages/app") is None
