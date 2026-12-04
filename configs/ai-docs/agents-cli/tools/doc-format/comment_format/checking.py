import os
import re
import subprocess
import sys
from pathlib import Path

from input_readability import cannot_read_message

from .cli_args import PROGRAM, CommandError, Options
from .languages import Language, try_resolve_language
from .lexing import JS_SPACE_CLASS, JS_WHITESPACE
from .rules import CommentReport, check_comments, filter_changed_lines


CHANGED_LINES_SCRIPT = Path(__file__).resolve().parents[1] / "get-changed-lines.py"
COMMENT_MARKER = re.compile(rf"^{JS_SPACE_CLASS}*(?:/\*\*|\*/|//|/\*|#|\*){JS_SPACE_CLASS}?")
BACKTICK_SPAN = re.compile(r"`[^`]*`")
PROSE_SPACE = re.compile(rf"{JS_SPACE_CLASS}+")
EDGE_PUNCTUATION = re.compile(r"^[\W_]+|[\W_]+$")


def read_utf8(file: str) -> str:
    try:
        with open(file, encoding="utf-8", newline="") as source:
            return source.read()
    except (OSError, UnicodeDecodeError) as error:
        raise CommandError(cannot_read_message(PROGRAM, file, error)) from error


def _target_directory(file: str) -> str:
    return os.path.dirname(os.path.abspath(file))


def changed_lines(file: str) -> set[int]:
    heading = f"{PROGRAM}: could not determine changed lines for {file}"
    try:
        result = subprocess.run(
            [sys.executable, str(CHANGED_LINES_SCRIPT), os.path.basename(file)],
            cwd=_target_directory(file),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        raise CommandError(heading) from error

    if result.stderr:
        # Preserve the child stderr forwarded by the Node CLI.
        sys.stderr.buffer.write(result.stderr)
        sys.stderr.buffer.flush()
    if result.returncode:
        detail = result.stderr.decode("utf-8", errors="replace").strip(JS_WHITESPACE)
        raise CommandError(f"{heading}\n{detail}" if detail else heading)
    try:
        return {int(line) for line in result.stdout.splitlines() if line.strip()}
    except ValueError as error:
        raise CommandError(f"{heading}\nExpected one line number per row.") from error


def comment_language(file: str, text: str, override: str | None) -> Language:
    language = try_resolve_language(file, text, override)
    if language is None:
        raise CommandError(f"{PROGRAM}: cannot tell what language {file} is - pass --lang")
    return language


def check_file(file: str, options: Options) -> CommentReport:
    text = read_utf8(file)
    language = comment_language(file, text, options.language)
    report = check_comments(text, file, language, options.max_chars, options.max_lines)
    if options.changed_only:
        return filter_changed_lines(report, changed_lines(file), fix=options.fix)
    return report


def _head_version(file: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", "show", f"HEAD:./{os.path.basename(file)}"],
            cwd=_target_directory(file),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        return None
    if result.returncode:
        return None
    return result.stdout.decode("utf-8", errors="replace")


def _comment_prose(text: str, file: str, override: str | None) -> str:
    language = comment_language(file, text, override)
    lines = [
        COMMENT_MARKER.sub("", line, count=1)
        for start, end in language.scan(text, file)
        for line in text[start:end].split("\n")
    ]
    return " ".join(lines)


def _comment_words(prose: str) -> dict[str, None]:
    spans = (PROSE_SPACE.sub(" ", span).lower() for span in BACKTICK_SPAN.findall(prose))
    words = dict.fromkeys(spans)
    plain_prose = BACKTICK_SPAN.sub(" ", prose)
    for raw in PROSE_SPACE.split(plain_prose):
        word = EDGE_PUNCTUATION.sub("", raw).lower()
        if word:
            words[word] = None
    return words


def lost_comment_words(file: str, override: str | None) -> list[str]:
    previous = _head_version(file)
    if previous is None:
        return []
    previous_words = _comment_words(_comment_prose(previous, file, override))
    current_words = _comment_words(_comment_prose(read_utf8(file), file, override))
    return [word for word in previous_words if word not in current_words]
