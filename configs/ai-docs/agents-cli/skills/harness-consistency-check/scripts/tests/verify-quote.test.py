import array
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import re
import subprocess
import termios
import time

import pytest
from child_process_env import with_coverage_collector_variables


VERIFIER = Path(__file__).resolve().parents[1] / "verify-quote.py"
PROCESS_TIMEOUT = 5
EM_SPACE = "\u2003".encode()
PLAIN_LINES = b"first\nsecond\n"
EM_SPACE_LINES = b"first" + EM_SPACE + b"\nsecond\n"
MISMATCH = "ERROR: quote not found verbatim (as a contiguous block) in {target}"
MISSING = "ERROR: target file not found: {target}"
EMPTY = "ERROR: empty quote given on stdin"
USAGE = "ERROR: usage: verify-quote.py <file> (quote piped via stdin)"
HELP = rb"""verify-quote.py - Verify a claimed quote against a file

Reads the quote from stdin and the file fresh on each invocation.
Matches a literal fragment across contiguous lines, ignoring trailing
whitespace on each line. A claimed blank line must appear in the file.

Usage:
  verify-quote.py <file>
  <quote text piped in via stdin>

Examples:
  printf 'exact line from the file' | verify-quote.py notes.md
  printf 'line one\nline two' | verify-quote.py notes.md

Exit codes:
  0 - quote found verbatim, as a contiguous block
  1 - quote not found, empty quote, or invalid input
      (diagnostic printed to stderr)
"""


def locale_env(**settings):
    return with_coverage_collector_variables({"PATH": os.environ.get("PATH", os.defpath), **settings})


def verify(*args, quote, env=None):
    return subprocess.run(
        [VERIFIER, *args],
        input=quote,
        capture_output=True,
        env=locale_env(LC_ALL="C") if env is None else env,
        timeout=PROCESS_TIMEOUT,
        check=False,
    )


def verdict(result):
    return result.returncode, result.stdout, result.stderr


def expected_verdict(error, *, target=None):
    if error is None:
        return 0, b"", b""
    detail = error.format(target=target)
    return 1, b"", (detail + "\n").encode()


@pytest.mark.parametrize(
    ("name", "source", "quote", "error"),
    [
        pytest.param(
            "notes.md",
            b"First line of the file.\n"
            b"The exact line we will quote back.\n"
            b"Last line of the file.\n",
            b"The exact line we will quote back.",
            None,
            id="whole-line",
        ),
        pytest.param(
            "notes.md",
            b"Intro line.\n- [Instruction] Prefer CLI scripts + skills over MCP servers - use MCP "
            b"only for capabilities CLI + skills can't provide.\nOutro line.\n",
            b"Prefer CLI scripts + skills over MCP servers",
            None,
            id="line-fragment",
        ),
        pytest.param(
            "notes.md", b"prefix middle suffix\n", b"middle\n", None, id="terminated-fragment"
        ),
        pytest.param(
            "notes.md",
            b"Intro line.\nBlock line one.\nBlock line two.\nBlock line three.\nOutro line.\n",
            b"Block line one.\nBlock line two.\nBlock line three.",
            None,
            id="contiguous-block",
        ),
        pytest.param(
            "notes.md",
            b"Intro line.\nLine with trailing spaces.   \nOutro line.\n",
            b"Line with trailing spaces.",
            None,
            id="trailing-whitespace",
        ),
        pytest.param(
            "notes.md",
            b"Intro line.\nThis looks like it could match a regex: aYc\nOutro line.\n",
            b"a.c[x]*",
            MISMATCH,
            id="literal-not-regex",
        ),
        pytest.param(
            "notes.md",
            b"First line of the file.\nSecond line of the file.\n",
            b"This text does not exist anywhere in the file.",
            MISMATCH,
            id="absent-quote",
        ),
        pytest.param(
            "notes.md",
            b"Block line one.\nUnrelated line in between.\nBlock line two.\n",
            b"Block line one.\nBlock line two.",
            MISMATCH,
            id="separated-lines",
        ),
        pytest.param(
            "notes.md",
            b"Block line one.\nUnrelated line in between.\nBlock line two.\n",
            b"Block line two.\nBlock line one.",
            MISMATCH,
            id="reordered-lines",
        ),
        pytest.param(
            "notes with spaces.md",
            b"prefix first\nnext line\n",
            b"first\n\n",
            MISMATCH,
            id="absent-blank-before-text",
        ),
        pytest.param(
            "notes with spaces.md",
            b"prefix first\n",
            b"first\n \t",
            MISMATCH,
            id="absent-blank-at-eof",
        ),
        pytest.param(
            "notes with spaces.md",
            b"prefix first\r\n \v",
            b"first\r\n \t",
            None,
            id="unterminated-source-blank",
        ),
        pytest.param(
            "notes with spaces.md",
            b"prefix first\r\n \v",
            b"first\r\n\r\n\r\n",
            MISMATCH,
            id="only-one-of-two-blanks",
        ),
        pytest.param(
            "notes with spaces.md",
            b"prefix first \r\n\r\nnext line\r\n",
            b"first\t\r\n\r\n",
            None,
            id="blank-before-text",
        ),
        pytest.param(
            "notes.md", b"first\n\n\n", b"first\n\n\n", None, id="two-terminal-blanks"
        ),
        pytest.param(
            "notes.md",
            b"prefix a.c[x]* \r\n\r\n  second line suffix\r\n",
            b"a.c[x]*\t\r\n\r\n  second line\r\n",
            None,
            id="literal-fragments-and-blank",
        ),
        pytest.param(
            "notes.md",
            b"prefix a.c[x]* \r\n\r\n  second line suffix\r\n",
            b"a.c[x]*\n\nsecond line\n",
            MISMATCH,
            id="different-indentation",
        ),
        pytest.param(
            "notes.md",
            b"prefix a.c[x]* \r\n\r\n  second line suffix\r\n",
            b" \t\r\n\r\n",
            EMPTY,
            id="whitespace-only",
        ),
        pytest.param(
            "notes.md", b"prefix a.cx suffix\n", b"a.c[x]*", MISMATCH, id="literal-not-glob"
        ),
    ],
)
def test_quote_matching(tmp_path, name, source, quote, error):
    target = tmp_path / name
    target.write_bytes(source)

    assert verdict(verify(target, quote=quote)) == expected_verdict(error, target=target)


@pytest.fixture(scope="module")
def installed_locales():
    result = subprocess.run(
        ["locale", "-a"],
        capture_output=True,
        text=True,
        env=locale_env(LC_ALL="C"),
        timeout=PROCESS_TIMEOUT,
        check=True,
    )
    return result.stdout.splitlines()


@pytest.fixture
def utf8_environment(request, installed_locales):
    utf8_locale_name = re.compile(r"C\.utf-?8|en_US\.utf-?8", re.I)
    match = next(
        (name for name in installed_locales if utf8_locale_name.fullmatch(name)),
        None,
    )
    if match is None:
        pytest.skip("C.UTF-8 and en_US.UTF-8 are unavailable")
    return locale_env(**{request.param: match})


@pytest.fixture(scope="module")
def armenian_locale(installed_locales):
    name = "hy_AM.ARMSCII-8"
    if not any(locale_name.casefold() == name.casefold() for locale_name in installed_locales):
        pytest.skip(f"{name} is unavailable")

    probe = subprocess.run(
        [
            "python3",
            "-X",
            "utf8",
            "-c",
            "import codecs, locale\n"
            "charmap = locale.nl_langinfo(locale.CODESET)\n"
            "assert charmap.upper() == 'ARMSCII-8', charmap\n"
            "try:\n"
            "    codecs.lookup(charmap)\n"
            "except LookupError:\n"
            "    print(charmap.upper())\n"
            "else:\n"
            "    raise AssertionError('ARMSCII-8 unexpectedly has a Python codec')\n",
        ],
        capture_output=True,
        env=locale_env(LC_ALL=name, PYTHONCOERCECLOCALE="0"),
        timeout=PROCESS_TIMEOUT,
        check=False,
    )
    assert verdict(probe) == (0, b"ARMSCII-8\n", b"")
    return name


@pytest.mark.parametrize(
    ("setting", "source", "quote"),
    [
        pytest.param("LC_ALL", EM_SPACE_LINES, PLAIN_LINES, id="source-lc-all"),
        pytest.param("LANG", EM_SPACE_LINES, PLAIN_LINES, id="source-lang"),
        pytest.param("LC_ALL", PLAIN_LINES, EM_SPACE_LINES, id="quote-lc-all"),
    ],
)
def test_c_locale_preserves_em_space(tmp_path, setting, source, quote):
    target = tmp_path / "notes.md"
    target.write_bytes(source)
    result = verify(target, quote=quote, env=locale_env(**{setting: "C"}))

    assert verdict(result) == expected_verdict(MISMATCH, target=target)


@pytest.mark.parametrize(
    ("utf8_environment", "source", "quote", "error"),
    [
        pytest.param("LC_ALL", EM_SPACE_LINES, PLAIN_LINES, None, id="source-lc-all"),
        pytest.param("LANG", EM_SPACE_LINES, PLAIN_LINES, None, id="source-lang"),
        pytest.param("LC_CTYPE", EM_SPACE_LINES, PLAIN_LINES, None, id="source-lc-ctype"),
        pytest.param("LC_ALL", PLAIN_LINES, EM_SPACE_LINES, None, id="quote-lc-all"),
        pytest.param("LC_ALL", PLAIN_LINES, EM_SPACE + b"\n", EMPTY, id="empty-quote"),
        pytest.param(
            "LC_ALL",
            b"first\xff" + EM_SPACE + b"\nsecond\n",
            b"first\xff\nsecond\n",
            None,
            id="invalid-encoding-byte",
        ),
        pytest.param(
            "LC_ALL",
            b"first\xff" + EM_SPACE + b"\nsecond\n",
            b"first\xfe\nsecond\n",
            MISMATCH,
            id="different-invalid-encoding-byte",
        ),
    ],
    indirect=["utf8_environment"],
)
def test_utf8_locale_whitespace(tmp_path, utf8_environment, source, quote, error):
    target = tmp_path / "notes.md"
    target.write_bytes(source)
    result = verify(target, quote=quote, env=utf8_environment)

    assert verdict(result) == expected_verdict(error, target=target)


@pytest.mark.parametrize(
    ("source", "quote", "error"),
    [
        pytest.param(b"first \t\nsecond\n", PLAIN_LINES, None, id="trailing-ascii-whitespace"),
        pytest.param(
            b"first\xb2 \t\nsecond\n", b"first\xb2\nsecond\n", None, id="identical-high-byte"
        ),
        pytest.param(
            b"first\xb2 \t\nsecond\n", b"first\xb3\nsecond\n", MISMATCH, id="different-high-byte"
        ),
    ],
)
def test_native_armenian_locale_bytes(tmp_path, armenian_locale, source, quote, error):
    target = tmp_path / "notes.md"
    target.write_bytes(source)
    result = verify(target, quote=quote, env=locale_env(LC_ALL=armenian_locale))

    assert verdict(result) == expected_verdict(error, target=target)


def test_reads_current_wording_on_each_call(tmp_path):
    target = tmp_path / "notes.md"
    initial = b"initial wording\n"
    edited = b"edited wording\n"
    target.write_bytes(initial)
    assert verdict(verify(target, quote=initial)) == (0, b"", b"")

    target.write_bytes(edited)
    assert verdict(verify(target, quote=initial)) == expected_verdict(MISMATCH, target=target)
    assert verdict(verify(target, quote=edited)) == (0, b"", b"")


@contextmanager
def verifier_with_open_stdin(target):
    reader, writer = os.pipe()
    with os.fdopen(reader, "rb") as read_end, os.fdopen(writer, "wb") as write_end:
        write_end.write(b"initial wording\n")
        write_end.flush()
        with subprocess.Popen(
            [VERIFIER, target],
            stdin=read_end,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=locale_env(LC_ALL="C"),
        ) as child:
            try:
                yield child, read_end, write_end
            finally:
                stop_running_verifier(child)


def stop_running_verifier(child):
    if child.poll() is None:
        child.kill()
        child.communicate()


def wait_for_stdin_read(read_end):
    deadline = time.monotonic() + PROCESS_TIMEOUT
    remaining = array.array("i", [0])
    while time.monotonic() < deadline:
        fcntl.ioctl(read_end.fileno(), termios.FIONREAD, remaining)
        if not remaining[0]:
            return
        time.sleep(0.005)
    raise TimeoutError("verifier did not read from stdin")


def test_missing_target_exits_before_stdin_closes(tmp_path):
    target = tmp_path / "notes.md"
    with verifier_with_open_stdin(target) as (child, _, _):
        stdout, stderr = child.communicate(timeout=PROCESS_TIMEOUT)

    assert (child.returncode, stdout, stderr) == expected_verdict(MISSING, target=target)


def test_reads_target_after_quote_reaches_eof(tmp_path):
    target = tmp_path / "notes.md"
    target.write_bytes(b"initial wording\n")
    with verifier_with_open_stdin(target) as (child, read_end, write_end):
        wait_for_stdin_read(read_end)
        assert child.poll() is None
        target.write_bytes(b"edited wording\n")
        write_end.close()
        stdout, stderr = child.communicate(timeout=PROCESS_TIMEOUT)

    assert (child.returncode, stdout, stderr) == expected_verdict(MISMATCH, target=target)


def test_missing_file(tmp_path):
    target = tmp_path / "does-not-exist.md"

    assert verdict(verify(target, quote=b"anything")) == expected_verdict(MISSING, target=target)


def test_missing_argument():
    assert verdict(verify(quote=b"")) == expected_verdict(USAGE)


def test_directory_target(tmp_path):
    assert verdict(verify(tmp_path, quote=b"quote\n")) == expected_verdict(MISSING, target=tmp_path)


def test_fifo_target_without_writer(tmp_path):
    target = tmp_path / "quotes.pipe"
    os.mkfifo(target)

    assert verdict(verify(target, quote=b"quote\n")) == expected_verdict(MISSING, target=target)


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_help(flag):
    assert verdict(verify(flag, quote=b"")) == (0, HELP, b"")
