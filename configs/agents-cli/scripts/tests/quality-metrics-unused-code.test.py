import importlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import SCRIPTS_DIR

sys.path.insert(0, str(SCRIPTS_DIR))

unused_code = importlib.import_module("quality_metrics.unused_code")
eslint_config = importlib.import_module("quality_metrics.eslint_flat_config")
touched = importlib.import_module("quality_metrics.touched")
tools = importlib.import_module("quality_metrics.tools")

PYTHON_UNUSED_IMPORT = "import os\n\nprint(1)\n"
PYTHON_ALL_USED = "import os\n\nprint(os.getcwd())\n"

# Assembled from parts so this file itself carries no literal
# suppression comment for the repo's suppression scanner.
PYTHON_SUPPRESSED = "import os  # no" + "qa: F401\n\nprint(1)\n"
JS_UNUSED_VARIABLE = "const leftover = 1;\nconsole.log(2);\n"
TS_UNUSED_VARIABLE = "const leftover: number = 1;\nconsole.log(2);\n"
TSX_UNUSED_VARIABLE = (
    "const leftover = 1;\n"
    "export const Greeting = () => <p>hello</p>;\n"
)
JS_SUPPRESSED = (
    "// eslint-" + "disable-next-line no-unused-vars\n"
    "const leftover = 1;\nconsole.log(2);\n"
)
BASH_UNUSED_VARIABLE = "#!/bin/bash\nleftover=1\necho hello\n"

# A leading `_` marks a name as unused on purpose, in each place
# a name can go unused; only `event`, on line 10, lacks it.
JS_UNDERSCORE_NAMES = (
    "export function onClick(_event) {\n"
    "  const _ignored = 1;\n"
    "  const [_first, second] = [1, 2];\n"
    "  try {\n"
    "    console.log(second);\n"
    "  } catch (_error) {\n"
    "    console.log(2);\n"
    "  }\n"
    "}\n"
    "export function onSubmit(event) {}\n"
)
TS_UNDERSCORE_NAMES = (
    JS_UNDERSCORE_NAMES
    .replace("(_event)", "(_event: MouseEvent)")
    .replace("(event)", "(event: SubmitEvent)")
)


def target_for(tmp_path, name, text, language):
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return touched.Target(path, language, None)


def single_record(target):
    records = unused_code.measure_unused_code(target)
    assert len(records) == 1
    return records[0]


def test_should_count_an_unused_python_import_on_its_line(tmp_path):
    target = target_for(tmp_path, "report.py", PYTHON_UNUSED_IMPORT, "python")

    record = single_record(target)

    assert (record["metric"], record["value"], record["limit"]) == ("unused_code", 1, 0)
    assert record["scope"] == "file"
    assert record["file"] == str(target.path)
    assert record["findings"] == [{"line": 1, "rule": "F401", "name": "os"}]


def test_should_count_zero_for_a_python_file_that_uses_its_import(tmp_path):
    target = target_for(tmp_path, "report.py", PYTHON_ALL_USED, "python")

    record = single_record(target)

    assert record["value"] == 0
    assert record["findings"] == []


def test_should_count_a_python_import_that_carries_a_noqa_comment(tmp_path):
    target = target_for(tmp_path, "report.py", PYTHON_SUPPRESSED, "python")

    assert single_record(target)["value"] == 1


def test_should_count_an_unused_javascript_variable_on_its_line(tmp_path):
    target = target_for(tmp_path, "cart.js", JS_UNUSED_VARIABLE, "js")

    record = single_record(target)

    assert record["value"] == 1
    assert record["findings"] == [
        {"line": 1, "rule": "no-unused-vars", "name": "leftover"}
    ]


def test_should_count_a_javascript_variable_under_an_inline_disable_comment(tmp_path):
    target = target_for(tmp_path, "cart.js", JS_SUPPRESSED, "js")

    assert single_record(target)["value"] == 1


def test_should_count_an_unused_typescript_variable_on_its_line(tmp_path):
    target = target_for(tmp_path, "cart.ts", TS_UNUSED_VARIABLE, "ts")

    record = single_record(target)

    assert record["value"] == 1
    assert record["findings"] == [
        {"line": 1, "rule": "@typescript-eslint/no-unused-vars", "name": "leftover"}
    ]


def test_should_parse_jsx_in_a_tsx_file_while_counting_its_unused_variable(tmp_path):
    target = target_for(tmp_path, "greeting.tsx", TSX_UNUSED_VARIABLE, "ts")

    assert single_record(target)["value"] == 1


@pytest.mark.parametrize("name, text, language, rule", [
    ("cart.js", JS_UNUSED_VARIABLE, "js", "no-unused-vars"),
    ("cart.ts", TS_UNUSED_VARIABLE, "ts", "@typescript-eslint/no-unused-vars"),
])
def test_should_lint_a_relative_target_path_like_its_absolute_form(
    tmp_path, monkeypatch, name, text, language, rule
):
    target_for(tmp_path, f"src/{name}", text, language)
    monkeypatch.chdir(tmp_path)
    relative = touched.Target(Path("src") / name, language, None)

    record = single_record(relative)

    assert record["findings"] == [{"line": 1, "rule": rule, "name": "leftover"}]


@pytest.mark.parametrize("name, text, language, rule", [
    ("handlers.js", JS_UNDERSCORE_NAMES, "js", "no-unused-vars"),
    ("handlers.ts", TS_UNDERSCORE_NAMES, "ts", "@typescript-eslint/no-unused-vars"),
])
def test_should_skip_unused_names_starting_with_an_underscore_but_count_the_others(
    tmp_path, name, text, language, rule
):
    target = target_for(tmp_path, name, text, language)

    record = single_record(target)

    assert record["findings"] == [{"line": 10, "rule": rule, "name": "event"}]


def test_should_raise_a_tool_error_when_eslint_ignores_the_file(tmp_path):
    target = target_for(
        tmp_path, "node_modules/pkg/index.js", JS_UNUSED_VARIABLE, "js"
    )

    with pytest.raises(tools.ToolError, match="ignored"):
        unused_code.measure_unused_code(target)


def test_names_the_source_file_and_io_failure_when_eslint_cannot_prepare_its_config(tmp_path, monkeypatch):
    target = target_for(tmp_path, "cart.js", JS_UNUSED_VARIABLE, "js")

    def deny_config_write(**kwargs):
        raise PermissionError("temporary directory is read-only")

    monkeypatch.setattr(unused_code, "eslint_flat_config", deny_config_write)

    with pytest.raises(tools.ToolError, match=r"cart\.js with ESLint: temporary directory is read-only"):
        unused_code.measure_unused_code(target)


@pytest.mark.parametrize("rule, extensions, options", [
    ("no-unused-vars", ["js", "jsx", "mjs", "cjs"], {
        "argsIgnorePattern": "^_", "varsIgnorePattern": "^_",
        "caughtErrorsIgnorePattern": "^_", "destructuredArrayIgnorePattern": "^_",
    }),
    ("@typescript-eslint/consistent-type-assertions", ["ts", "tsx", "mts", "cts"], {
        "assertionStyle": "never",
    }),
])
def test_emits_an_eslint_config_for_the_requested_rule_and_cleans_it_up(tmp_path, rule, extensions, options):
    node_tools = tmp_path / 'node tools "quoted"'
    node_tools.symlink_to(unused_code.NODE_TOOLS, target_is_directory=True)

    with eslint_config.eslint_flat_config(rule=rule, node_tools=node_tools) as path:
        assert path.name == "eslint.config.cjs"
        exported_config = tools.run_tool([
            "node", "-e",
            "const [config] = require(process.argv[1]); console.log(JSON.stringify({"
            "files: config.files, rules: config.rules, parserOptions: config.languageOptions.parserOptions, "
            "hasParser: typeof config.languageOptions.parser?.parseForESLint === 'function', "
            "plugins: Object.keys(config.plugins ?? {})}));",
            str(path),
        ])

    assert not path.exists()
    typescript = rule.startswith("@typescript-eslint/")
    assert json.loads(exported_config) == {
        "files": [f"**/*.{extension}" for extension in extensions],
        "parserOptions": {"ecmaFeatures": {"jsx": True}},
        "rules": {rule: ["error", options]},
        "hasParser": typescript,
        "plugins": ["@typescript-eslint"] if typescript else [],
    }


def test_should_count_an_unused_bash_variable_on_its_line(tmp_path):
    target = target_for(tmp_path, "deploy.sh", BASH_UNUSED_VARIABLE, "bash")

    record = single_record(target)

    assert record["value"] == 1
    assert record["findings"] == [{"line": 2, "rule": "SC2034", "name": "leftover"}]


def test_should_measure_nothing_for_go_because_its_compiler_rejects_unused_code(tmp_path):
    target = target_for(tmp_path, "main.go", "package main\n", "go")

    assert unused_code.measure_unused_code(target) == []
