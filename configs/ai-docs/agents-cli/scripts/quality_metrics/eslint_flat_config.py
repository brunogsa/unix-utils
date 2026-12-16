import json
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

JAVASCRIPT_UNUSED_RULE = "no-unused-vars"
TYPESCRIPT_UNUSED_RULE = "@typescript-eslint/no-unused-vars"
TYPESCRIPT_CAST_RULE = "@typescript-eslint/consistent-type-assertions"

JAVASCRIPT_FILES = ["**/*.js", "**/*.jsx", "**/*.mjs", "**/*.cjs"]
TYPESCRIPT_FILES = ["**/*.ts", "**/*.tsx", "**/*.mts", "**/*.cts"]
UNUSED_VARS_OPTIONS = {
    "argsIgnorePattern": "^_",
    "varsIgnorePattern": "^_",
    "caughtErrorsIgnorePattern": "^_",
    "destructuredArrayIgnorePattern": "^_",
}
OPTIONS_BY_RULE = {
    JAVASCRIPT_UNUSED_RULE: UNUSED_VARS_OPTIONS,
    TYPESCRIPT_UNUSED_RULE: UNUSED_VARS_OPTIONS,
    TYPESCRIPT_CAST_RULE: {"assertionStyle": "never"},
}


def _typescript_parser_config(node_tools):
    package_manifest = json.dumps(str(node_tools / "package.json"))
    return (
        f"const load = require('node:module').createRequire({package_manifest});\n"
        "const { parser, plugin } = load('typescript-eslint');\n"
        "config.languageOptions.parser = parser;\n"
        "config.plugins = { '@typescript-eslint': plugin };\n"
    )


@contextmanager
def eslint_flat_config(*, rule, node_tools):
    is_typescript = rule.startswith("@typescript-eslint/")
    config = {
        "files": TYPESCRIPT_FILES if is_typescript else JAVASCRIPT_FILES,
        "languageOptions": {"parserOptions": {"ecmaFeatures": {"jsx": True}}},
        "rules": {rule: ["error", OPTIONS_BY_RULE[rule]]},
    }
    config_source = f"const config = {json.dumps(config)};\n"
    if is_typescript:
        config_source += _typescript_parser_config(node_tools)
    with TemporaryDirectory(prefix="quality-metrics-eslint-") as directory:
        path = Path(directory) / "eslint.config.cjs"
        path.write_text(config_source + "module.exports = [config];\n", encoding="utf-8")
        yield path
