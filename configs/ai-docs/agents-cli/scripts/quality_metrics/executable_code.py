"""Tells a JS/TS file with no executable code - a type-only
file or a barrel of re-exports - from one a test can run.

The answer comes from the TypeScript parser and is only ever
yes when it is certain: a parse error, an unknown extension or
a failed parser call all answer no, so the file keeps its
measured reading.
"""

import functools
import json
from pathlib import Path

from quality_metrics.node_tools_install import NODE_TOOLS
from quality_metrics.tools import ToolError, run_command

JS_TS_SUFFIXES = frozenset({".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"})
DECLARATIONS_WITHOUT_EXECUTABLE_CODE = frozenset({
    "ImportDeclaration",
    "InterfaceDeclaration",
    "TypeAliasDeclaration",
})
JS_TS_SYNTAX_PROBE = """
const { readFileSync } = require('node:fs');
const { createRequire } = require('node:module');
const [manifest, path] = process.argv.slice(1);
const ts = createRequire(manifest)('typescript');
const source = ts.createSourceFile(path, readFileSync(path, 'utf8'), ts.ScriptTarget.Latest);
const statements = source.parseDiagnostics.length ? [] : source.statements.map(statement => {
    const result = { kind: ts.SyntaxKind[statement.kind] };
    if (ts.isExportDeclaration(statement)) {
        const clause = statement.exportClause;
        const elements = clause && ts.isNamedExports(clause) ? clause.elements : [];
        result.hasModule = statement.moduleSpecifier !== undefined;
        result.isTypeOnly = statement.isTypeOnly;
        result.elementTypeOnlyFlags = elements.map(element => element.isTypeOnly);
    }
    return result;
});
console.log(JSON.stringify(statements));
"""


def _is_without_executable_code(statement):
    if statement["kind"] == "ExportDeclaration":
        element_flags = statement["elementTypeOnlyFlags"]
        return statement["hasModule"] or statement["isTypeOnly"] or (
            bool(element_flags) and all(element_flags)
        )
    return statement["kind"] in DECLARATIONS_WITHOUT_EXECUTABLE_CODE


@functools.lru_cache(maxsize=None)
def has_no_executable_code(path):
    """True only when every top-level statement of the JS/TS
    file at `path` is an import, a re-export, a type-only
    export, a type alias or an interface."""
    if Path(path).suffix not in JS_TS_SUFFIXES:
        return False
    try:
        result = run_command([
            "node", "-e", JS_TS_SYNTAX_PROBE, "--", str(NODE_TOOLS / "package.json"), str(path),
        ])
        statements = json.loads(result.stdout) if result.returncode == 0 else []
    except (ToolError, json.JSONDecodeError):
        return False
    return bool(statements) and all(_is_without_executable_code(statement) for statement in statements)
