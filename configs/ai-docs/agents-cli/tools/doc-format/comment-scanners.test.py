import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))


@pytest.fixture(scope="module")
def python_docstrings():
    from comment_format import python

    return python


@pytest.fixture(scope="module")
def typescript():
    from comment_format import typescript

    return typescript


@pytest.mark.parametrize("is_mutation_copy", [False, True])
def test_typescript_install_is_based_at_the_formatter_directory(tmp_path, typescript, is_mutation_copy):
    formatter = tmp_path / "doc-format"
    module_root = formatter / "mutants" if is_mutation_copy else formatter
    scanner = module_root / "comment_format" / "typescript.py"

    assert typescript._formatter_directory(scanner) == formatter


def comment_slices(file, text):
    from comment_format.languages import try_resolve_language

    language = try_resolve_language(file, text)
    assert language is not None
    return [text[start:end] for start, end in language.scan(text, file)]


@pytest.mark.parametrize(
    ("file", "text", "comments"),
    [
        pytest.param(
            "script.sh",
            'echo "outer $(echo \"inner # literal\") # literal" # real\n'
            "cat <<-'BODY'\n\t# body\n\tBODY\n"
            "printf '%s' ${values#prefix} # final",
            ["# real", "# final"],
            id="shell-substitution-heredoc-and-word-boundary",
        ),
        pytest.param(
            "script.sh",
            'echo "unterminated $(echo \"# literal\")\n# literal',
            [],
            id="unterminated-shell-quote",
        ),
        pytest.param(
            "value.jsonc",
            '{"url":"https://example.org"} // outside\r\n/*last*/',
            ["// outside\r", "/*last*/"],
            id="jsonc-crlf-and-block-comment",
        ),
        pytest.param(
            "value.go",
            'value := `text /* literal */ // literal`\n// outside',
            ["// outside"],
            id="go-raw-string",
        ),
        pytest.param(
            "value.yaml",
            "items:\n  - data: |-\n      # literal\n  # real\n",
            ["# real"],
            id="yaml-indented-block-scalar",
        ),
        pytest.param(
            "value.awk",
            "$0 ~ /[#]/ { ratio = a / b # outside\n}",
            ["# outside"],
            id="awk-pattern-and-division",
        ),
        pytest.param(
            "value.tf",
            "value = <<-EOT\n  # literal\n  EOT\n// outside\n/* tail */",
            ["// outside", "/* tail */"],
            id="terraform-indented-heredoc",
        ),
        pytest.param(
            "value.lua",
            "value = [=[-- literal]=]\n--[==[first\n-- nested]==]\n-- last",
            ["--[==[first\n-- nested]==]", "-- last"],
            id="lua-long-bracket-level",
        ),
        pytest.param(
            "value.css",
            'a { background: URL(https://example.org/*literal*/); }/* real */',
            ["/* real */"],
            id="css-unquoted-url",
        ),
        pytest.param(
            "value.html",
            "<p>don't hide the comment</p><!-- one -->\n<!-- unterminated",
            ["<!-- one -->", "<!-- unterminated"],
            id="html-apostrophe-and-open-comment",
        ),
        pytest.param(
            "value.py",
            'value = """# literal\n# literal"""\r\n# outside',
            ["# outside"],
            id="python-triple-quoted-data",
        ),
    ],
)
def test_scanner_returns_only_comments_in_source_order(file, text, comments):
    assert comment_slices(file, text) == comments


def test_python_docstrings_are_separate_from_assigned_or_formatted_strings():
    from comment_format.languages import try_resolve_language

    text = (
        '\ufeff# before the docstring\n'
        'r"""module \U0001f600"""\n'
        'assigned = """data"""\n'
        'class Item: u"owner"; value = "data"\n'
        'async def parse(value: dict[str, str]):\n'
        '    """method"""\n'
        'def ignore():\n'
        '    f"formatted"\n'
        '    """too late"""'
    )
    language = try_resolve_language("item.py", text)
    assert language is not None and language.scan_width_only is not None
    ranges = language.scan_width_only(text)
    assert [text[start:end] for start, end in ranges] == [
        'r"""module \U0001f600"""', 'u"owner"', '"""method"""'
    ]


def test_docstring_rewrap_joins_prose_lines_without_crossing_paragraphs(python_docstrings):
    lines = [
        '    """Send the next batch.',
        "",
        "    Retry the delivery after a temporary outage",
        "    and report the result.",
        "",
        "    - Preserve the delivery receipt.",
        '    """',
    ]

    assert python_docstrings.wrap_docstring(lines, {2}, 37) == [
        '    """Send the next batch.',
        "",
        "    Retry the delivery after a",
        "    temporary outage and report the",
        "    result.",
        "",
        "    - Preserve the delivery receipt.",
        '    """',
    ]


def test_docstring_rewrap_preserves_nonbreaking_spaces_in_words(python_docstrings):
    lines = ['    """Send the service\u00a0update with the next batch."""']

    assert python_docstrings.wrap_docstring(lines, {0}, 33) == [
        '    """Send the service\u00a0update',
        '    with the next batch."""',
    ]


def test_lf_offsets_keep_crlf_bom_and_unicode_width():
    from comment_format.lexing import line_index_of, line_start_offsets, utf16_length

    text = "\ufeff\U0001f600\r\n# second\n"
    offsets = line_start_offsets(text)
    assert offsets == [0, 4, 13]
    assert [line_index_of(index, offsets) for index in (0, 3, 4, 12, 13)] == [0, 0, 1, 1, 2]
    assert utf16_length(text) == 14


def test_language_override_extension_and_shebang_order():
    from comment_format.languages import LANGUAGES, list_extensions, try_resolve_language

    shell = "#!/usr/bin/env -S bash -e"
    assert try_resolve_language("tool.py", shell, "go") is LANGUAGES["go"]
    assert try_resolve_language("tool.PY", shell) is LANGUAGES["python"]
    assert try_resolve_language("tool", shell) is LANGUAGES["shell"]
    assert try_resolve_language(".bash", "#!/usr/bin/env python3") is LANGUAGES["python"]
    assert try_resolve_language("tool", "# ordinary text") is None
    assert list_extensions() == (
        ".awk .bash .cjs .css .cts .go .htm .html .js .jsonc .jsx .ksh .lua "
        ".mjs .mts .py .pyi .sh .tf .tfvars .ts .tsx .yaml .yml .zsh"
    ).split()


@pytest.mark.parametrize(
    ("file", "language"),
    [
        ("..sh", "shell"),
        ("...sh", "shell"),
        ("a/..sh", "shell"),
        ("A..SH", "shell"),
        ("a/.b.sh", "shell"),
        (".x.ts", "typescript"),
        ("a/b.c.py", "python"),
        (".sh", None),
        ("a/.sh", None),
        ("..", None),
        ("...", None),
        ("....", None),
        ("x.", None),
        ("x..", None),
        ("a.b/c", None),
        ("x", None),
    ],
)
def test_extension_is_the_text_after_the_last_dot_unless_only_a_leading_dot_precedes_it(file, language):
    from comment_format.languages import LANGUAGES, try_resolve_language

    resolved = try_resolve_language(file, "# ordinary text")
    assert resolved is (LANGUAGES[language] if language else None)


@pytest.fixture
def local_node(monkeypatch):
    node = shutil.which("node")
    if node is None:
        pytest.skip("TypeScript comment scanning requires Node")
    for key in tuple(os.environ):
        if key not in {"PATH", "HOME", "TMPDIR", "NODE_PATH", "NODE_V8_COVERAGE"}:
            monkeypatch.delenv(key)


def test_typescript_template_and_astral_characters_keep_comment_boundaries(local_node, typescript):
    has_typescript = (typescript.installed_node_modules() / "typescript").is_dir()
    if not has_typescript and not os.environ.get("NODE_PATH"):
        pytest.skip("Install TypeScript beside the formatter or supply NODE_PATH")
    source = 'const x = `\U0001f600${{nested: `value ${fn()}`}.nested} // literal`; // \U0001f600\r\n/* final */'
    assert comment_slices("fixture.ts", source) == ["// \U0001f600", "/* final */"]


def test_scanner_uses_its_typescript_install_when_the_input_has_an_incompatible_one(
    local_node, monkeypatch, tmp_path, typescript,
):
    installed_typescript = typescript.installed_node_modules() / "typescript"
    if not installed_typescript.is_dir():
        pytest.skip("Install TypeScript beside the formatter")

    scanner_dir = tmp_path / "formatter"
    scanner_modules = scanner_dir / "node_modules"
    scanner_modules.mkdir(parents=True)
    (scanner_modules / "typescript").symlink_to(installed_typescript, target_is_directory=True)
    input_dir = tmp_path / "project"
    input_typescript = input_dir / "node_modules" / "typescript"
    input_typescript.mkdir(parents=True)
    (input_typescript / "index.js").write_text("module.exports = {};", encoding="utf-8")
    monkeypatch.delenv("NODE_PATH", raising=False)
    monkeypatch.setattr(typescript, "SCANNER_MODULE", scanner_dir / "typescript.py")
    monkeypatch.setattr(typescript, "NODE_MODULES", tmp_path / "missing_modules")

    source = "const ready = true; // recorded\n"
    assert comment_slices(input_dir / "fixture.ts", source) == ["// recorded"]


def test_scanner_request_identifies_formatter_install_location(monkeypatch, tmp_path, typescript):
    formatter = tmp_path / "formatter" / "comment_format" / "typescript.py"
    monkeypatch.setattr(typescript, "SCANNER_MODULE", formatter)

    def run_scanner(command, **kwargs):
        assert command[-1] == str(formatter)
        return subprocess.CompletedProcess(command, 0, '[{"start":0,"end":10}]', "")

    monkeypatch.setattr(typescript, "subprocess", SimpleNamespace(run=run_scanner))
    assert typescript.scan_typescript_comments("// example", "fixture.ts") == [(0, 10)]


def test_missing_scanner_reports_the_target_and_install_command(local_node, monkeypatch, tmp_path, typescript):
    monkeypatch.delenv("NODE_PATH", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(typescript, "SCANNER_MODULE", tmp_path / "typescript.py")
    monkeypatch.setattr(typescript, "NODE_MODULES", tmp_path / "node_modules")
    target = str(tmp_path / "fixture.ts")
    with pytest.raises(typescript.TypeScriptScannerError, match="no TypeScript with a JS scanner API") as error:
        typescript.scan_typescript_comments("// example", target)
    assert target in str(error.value)
    assert "run install.sh" in str(error.value)


@pytest.mark.parametrize(
    "response",
    ["{}", "not json", '[{"start":1}]', '[{"start":0,"end":99}]', '[{"start":11,"end":12}]'],
    ids=["object", "not-json", "missing-end", "past-source", "mid-surrogate"],
)
def test_malformed_scanner_reply_is_rejected_instead_of_read_as_no_comments(response, typescript):
    with pytest.raises(typescript.TypeScriptScannerError, match="invalid TypeScript scanner response for f.ts"):
        typescript._decode_ranges('const a = "\U0001f600"; // x', response, "f.ts")


def test_missing_node_reports_that_the_scanner_cannot_start(monkeypatch, tmp_path, typescript):
    monkeypatch.setenv("PATH", str(tmp_path))
    diagnostic = "cannot start the TypeScript scanner for f.ts: .*'node'"
    with pytest.raises(typescript.TypeScriptScannerError, match=diagnostic):
        typescript.scan_typescript_comments("// example", "f.ts")


def test_scanner_crash_without_stderr_reports_its_exit_status(monkeypatch, tmp_path, typescript):
    fake_node = tmp_path / "node"
    fake_node.write_text("#!/bin/sh\nexit 3\n")
    fake_node.chmod(0o755)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(typescript.TypeScriptScannerError, match="^TypeScript scanner exited 3 for f.ts$"):
        typescript.scan_typescript_comments("// example", "f.ts")


HIDE_TYPESCRIPT_PRELOAD = """\
const Module = require('node:module');
const resolveFilename = Module._resolveFilename;
Module._resolveFilename = function (request, ...rest) {
  if (request === 'typescript') {
    throw new Error('typescript hidden by the test preload');
  }
  return resolveFilename.call(this, request, ...rest);
};
"""


def test_bridge_reports_the_target_when_every_typescript_lookup_throws(
    local_node, tmp_path, monkeypatch, typescript,
):
    preload = tmp_path / "hide-typescript.js"
    preload.write_text(HIDE_TYPESCRIPT_PRELOAD)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("NODE_OPTIONS", "--require ./hide-typescript.js")
    target = str(tmp_path / "fixture.ts")
    with pytest.raises(typescript.TypeScriptScannerError) as error:
        typescript.scan_typescript_comments("// example", target)
    assert str(error.value) == (
        f"no TypeScript with a JS scanner API found for {target} - "
        "run install.sh, or 'npm install' in this script's own directory"
    )
