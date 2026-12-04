import os
import shutil
import sys
from pathlib import Path

import pytest

FORMATTER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(FORMATTER))


def comment_slices(file, text):
    from comment_format.languages import try_resolve_language

    language = try_resolve_language(file, text)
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
    ranges = language.scan_width_only(text)
    assert [text[start:end] for start, end in ranges] == [
        'r"""module \U0001f600"""', 'u"owner"', '"""method"""'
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
        if key not in {"PATH", "HOME", "TMPDIR", "NODE_PATH"}:
            monkeypatch.delenv(key)


def test_typescript_template_and_astral_characters_keep_comment_boundaries(local_node):
    if not (FORMATTER / "node_modules" / "typescript").is_dir() and not os.environ.get("NODE_PATH"):
        pytest.skip("Install TypeScript beside the formatter or supply NODE_PATH")
    source = 'const x = `\U0001f600${{nested: `value ${fn()}`}.nested} // literal`; // \U0001f600\r\n/* final */'
    assert comment_slices("fixture.ts", source) == ["// \U0001f600", "/* final */"]


def test_missing_scanner_reports_the_target_and_install_command(local_node, monkeypatch, tmp_path):
    from comment_format import typescript

    monkeypatch.delenv("NODE_PATH", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    adapter = tmp_path / "read-typescript-comments.js"
    shutil.copy2(typescript.ADAPTER, adapter)
    monkeypatch.setattr(typescript, "ADAPTER", adapter)
    target = str(tmp_path / "fixture.ts")
    with pytest.raises(typescript.TypeScriptScannerError, match="no TypeScript with a JS scanner API") as error:
        typescript.scan_typescript_comments("// example", target)
    assert target in str(error.value)
    assert "run install.sh" in str(error.value)
