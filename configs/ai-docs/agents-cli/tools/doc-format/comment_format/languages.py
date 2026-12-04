import re
from collections.abc import Callable
from dataclasses import dataclass
from os.path import basename
from pathlib import Path

from .dialects import AWK, GO, JSONC, YAML, shell_dialect, terraform_dialect
from .lexing import (
    JS_SPACE_CLASS,
    CommentRange,
    Dialect,
    index_at_line_end,
    scan_comment_ranges,
)
from .markup_dialects import CSS, HTML, LUA
from .python import PYTHON, scan_python_docstrings
from .typescript import scan_typescript_comments


FileName = str | Path
Scanner = Callable[[str, FileName], list[CommentRange]]
WidthScanner = Callable[[str], list[CommentRange]]
BLOCK_DELIMITER = re.compile(r"^(?:\*/|/\*)\Z")
BLOCK_BLANK = re.compile(r"^(?:\*|//)?\Z")
BLOCK_PREFIX = re.compile(rf"^(?:\*|//){JS_SPACE_CLASS}?")
HASH_BLANK = re.compile(r"^#\Z")
HASH_PREFIX = re.compile(rf"^#{JS_SPACE_CLASS}?")
OPEN_BRACKET = re.compile(r"[{(\[]\Z")
COLON = re.compile(r":\Z")
CASE = re.compile(rf"^(?:case\b[^\n\r\u2028\u2029]*|default){JS_SPACE_CLASS}*:\Z", re.ASCII)
CLOSE_PAREN = re.compile(r"\)\Z")


def generic_scanner(dialect: Dialect | Callable[[], Dialect]) -> Scanner:
    def scan(text: str, _file: FileName) -> list[CommentRange]:
        return scan_comment_ranges(text, dialect() if callable(dialect) else dialect)

    return scan


@dataclass(frozen=True)
class Language:
    extensions: tuple[str, ...]
    scan: Scanner
    blank_re: re.Pattern[str]
    prefix_re: re.Pattern[str]
    scope_openers: tuple[re.Pattern[str], ...] = (OPEN_BRACKET,)
    delimiter_re: re.Pattern[str] | None = None
    shebang_re: re.Pattern[str] | None = None
    scan_width_only: WidthScanner | None = None


LANGUAGES = {
    "typescript": Language(
        extensions=(".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs"),
        scan=scan_typescript_comments,
        blank_re=BLOCK_BLANK,
        prefix_re=BLOCK_PREFIX,
        scope_openers=(OPEN_BRACKET, CASE),
        delimiter_re=re.compile(r"^(?:/\*\*|\*/|/\*)\Z"),
        shebang_re=re.compile(r"\b(?:node|bun|deno|ts-node)\b", re.ASCII),
    ),
    "shell": Language(
        extensions=(".sh", ".bash", ".zsh", ".ksh"),
        scan=generic_scanner(shell_dialect),
        blank_re=HASH_BLANK,
        prefix_re=HASH_PREFIX,
        scope_openers=(OPEN_BRACKET, re.compile(r"\b(?:then|else|do|in)\Z", re.ASCII), CLOSE_PAREN),
        shebang_re=re.compile(r"\b(?:bash|sh|zsh|ksh|dash)\b", re.ASCII),
    ),
    "python": Language(
        extensions=(".py", ".pyi"),
        scan=generic_scanner(PYTHON),
        blank_re=HASH_BLANK,
        prefix_re=HASH_PREFIX,
        scope_openers=(COLON, OPEN_BRACKET),
        shebang_re=re.compile(r"\bpython[0-9.]*\b", re.ASCII),
        scan_width_only=scan_python_docstrings,
    ),
    "jsonc": Language(
        extensions=(".jsonc",),
        scan=generic_scanner(JSONC),
        blank_re=BLOCK_BLANK,
        prefix_re=BLOCK_PREFIX,
        delimiter_re=BLOCK_DELIMITER,
    ),
    "go": Language(
        extensions=(".go",),
        scan=generic_scanner(GO),
        blank_re=BLOCK_BLANK,
        prefix_re=BLOCK_PREFIX,
        scope_openers=(OPEN_BRACKET, CASE),
        delimiter_re=BLOCK_DELIMITER,
    ),
    "yaml": Language(
        extensions=(".yaml", ".yml"),
        scan=generic_scanner(YAML),
        blank_re=HASH_BLANK,
        prefix_re=HASH_PREFIX,
        scope_openers=(COLON, OPEN_BRACKET),
    ),
    "awk": Language(
        extensions=(".awk",),
        scan=generic_scanner(AWK),
        blank_re=HASH_BLANK,
        prefix_re=HASH_PREFIX,
        shebang_re=re.compile(r"\b[gmn]?awk\b", re.ASCII),
    ),
    "terraform": Language(
        extensions=(".tf", ".tfvars"),
        scan=generic_scanner(terraform_dialect),
        blank_re=re.compile(r"^(?:\*|#|//)?\Z"),
        prefix_re=re.compile(rf"^(?:\*|#|//){JS_SPACE_CLASS}?"),
        delimiter_re=BLOCK_DELIMITER,
    ),
    "lua": Language(
        extensions=(".lua",),
        scan=generic_scanner(LUA),
        blank_re=re.compile(r"^(?:--)?\Z"),
        prefix_re=re.compile(rf"^--{JS_SPACE_CLASS}?"),
        scope_openers=(OPEN_BRACKET, CLOSE_PAREN, re.compile(r"\b(?:then|else|do|repeat)\Z", re.ASCII)),
        delimiter_re=re.compile(r"^(?:--\[=*\[|(?:--)?\]=*\])\Z"),
        shebang_re=re.compile(r"\blua(?:jit)?[0-9.]*\b", re.ASCII),
    ),
    "css": Language(
        extensions=(".css",),
        scan=generic_scanner(CSS),
        blank_re=re.compile(r"^\*?\Z"),
        prefix_re=re.compile(rf"^\*?{JS_SPACE_CLASS}?"),
        delimiter_re=BLOCK_DELIMITER,
    ),
    "html": Language(
        extensions=(".html", ".htm"),
        scan=generic_scanner(HTML),
        blank_re=re.compile(r"^\Z"),
        prefix_re=re.compile(r"^"),
        scope_openers=(re.compile(r"<[a-zA-Z][^>]*(?<!/)>\Z"),),
        delimiter_re=re.compile(r"^(?:<!--|-->)\Z"),
    ),
}

LANGUAGE_BY_EXTENSION = {
    extension: language
    for language in LANGUAGES.values()
    for extension in language.extensions
}


def list_extensions() -> list[str]:
    return sorted(LANGUAGE_BY_EXTENSION)


def _node_style_extension(file: FileName) -> str:
    base = basename(file)
    dot = base.rfind(".")
    if dot <= 0 or base == "..":
        return ""
    return base[dot:]


def is_markdown(file: FileName) -> bool:
    return _node_style_extension(file).lower() == ".md"


def try_resolve_language(file: FileName, text: str, override: str | None = None) -> Language | None:
    if override:
        return LANGUAGES.get(override)
    extension = _node_style_extension(file).lower()
    language = LANGUAGE_BY_EXTENSION.get(extension)
    if language is not None:
        return language
    if not text.startswith("#!"):
        return None
    shebang = text[:index_at_line_end(text, 0)]
    for candidate in LANGUAGES.values():
        if candidate.shebang_re and candidate.shebang_re.search(shebang):
            return candidate
    return None
