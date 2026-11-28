#!/usr/bin/env python3
# type-cast-guard - Deny net-new TypeScript type casts in a
#   tool call.
#
# Usage (PreToolUse hook, matcher set in settings.json and
# codex/hooks.json):
#   type-cast-guard.py < tool-call.json
#
# stdin: the PreToolUse JSON payload.
#
# env: TYPE_CAST_GUARD_ESLINT overrides the eslint binary path.
#
# stdout: a deny decision as JSON when an edit adds a cast to a
#   .ts, .tsx, .mts or .cts file, or a Codex patch cannot be
#   read; nothing otherwise
#
# exit: 0 always; the deny lives in the JSON, and malformed
#   input fails open

import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

HOOKS_DIR = Path(__file__).resolve().parent
LIB_DIR = HOOKS_DIR / "lib"
NODE_TOOLS = HOOKS_DIR.parent / "scripts" / "quality_metrics" / "node_tools"
DEFAULT_ESLINT = NODE_TOOLS / "node_modules" / ".bin" / "eslint"

# The config quality_metrics/type_casts.py counts with, so the
# guard and the metric agree on what a cast is.
CASTS_CONFIG = NODE_TOOLS / "eslint.casts.config.mjs"
ESLINT_OVERRIDE_VARIABLE = "TYPE_CAST_GUARD_ESLINT"
CAST_RULE = "@typescript-eslint/consistent-type-assertions"
IGNORED_FILE_MESSAGE = "File ignored"
ESLINT_TIMEOUT_SECONDS = 20
TYPESCRIPT_SUFFIXES = (".ts", ".tsx", ".mts", ".cts")
JSX_SUFFIX = ".tsx"

# Text with neither token cannot hold a cast, so ESLint never
# runs on it.
CAST_TOKEN = re.compile(r"\bas\b|<")

# The text scan below runs only when ESLint cannot count.
COMMENT_OR_LITERAL = re.compile(
    r"//[^\n]*|/\*.*?\*/"
    r"|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`",
    re.DOTALL,
)
IMPORT_EXPORT_ALIAS = re.compile(
    r"\b(?:import|export)\s+(?:type\s+)?\{[^}]*\}|\*\s*as\s+[\w$]+")
AS_CAST = re.compile(r"(?<![.\w$])as\s+(?!const\b)(?=[\w$({\[\"'`])")
ANGLE_CAST_CANDIDATE = re.compile(
    r"<\s*[A-Za-z_$][\w$.\[\]\s,|&]*(?:<[^<>]*>)?[\w$.\[\]\s,|&]*>\s*(?=[\w$(\[])")
GENERIC_ARROW_PARAMETERS = re.compile(r"\([^()]*\)\s*(?::[^=;{]*)?=>")
TRAILING_WORD = re.compile(r"[\w$]+$")
CODE_BEFORE_GENERIC = re.compile(r"[\w$)\].>]$")

# A `<T>` after one of these words starts an expression, so it
# is a cast; after any other word it is a generic argument.
WORDS_BEFORE_EXPRESSION = frozenset(
    {"return", "typeof", "await", "yield", "case", "throw", "in", "of", "void", "delete", "else", "do"})


class EslintIgnoredFile(Exception):
    """ESLint skips the path, as it does under node_modules."""


class EslintUnavailable(Exception):
    """ESLint is missing, crashed, or cannot parse the text."""


class NewCasts(NamedTuple):
    added: int
    lines: tuple
    text_scan_reason: str | None


def is_typescript_path(file_path):
    return file_path.lower().endswith(TYPESCRIPT_SUFFIXES)


def eslint_binary():
    return os.environ.get(ESLINT_OVERRIDE_VARIABLE) or str(DEFAULT_ESLINT)


def eslint_messages(text, path):
    """Lint text as if it were path, from the filesystem root so
    ESLint's default node_modules ignore sees the whole path."""
    command = [
        eslint_binary(), "-c", str(CASTS_CONFIG), "--no-inline-config",
        "-f", "json", "--stdin", "--stdin-filename", str(path),
    ]
    try:
        result = subprocess.run(
            command, input=text, capture_output=True, text=True,
            cwd="/", timeout=ESLINT_TIMEOUT_SECONDS)
        file_results = json.loads(result.stdout)
        return [message for file_result in file_results for message in file_result["messages"]]
    except (OSError, subprocess.TimeoutExpired, ValueError, TypeError, KeyError) as error:
        raise EslintUnavailable(f"ESLint did not run ({type(error).__name__}: {error})") from error


def eslint_cast_lines(text, path):
    """Return the line of every cast ESLint reports in text."""
    lines = []
    for message in eslint_messages(text, path):
        rule = message.get("ruleId")
        if rule == CAST_RULE:
            lines.append(message.get("line"))
        elif rule is None and str(message.get("message", "")).startswith(IGNORED_FILE_MESSAGE):
            raise EslintIgnoredFile(message["message"])
        elif rule is None and message.get("fatal"):
            raise EslintUnavailable(f"ESLint could not parse the code ({message.get('message')})")
    return lines


def blank_comment_or_literal(match):
    quote = match.group(0)[0]
    return quote * 2 if quote in "\"'`" else " "


def is_angle_cast(code, match):
    before = code[:match.start()].rstrip()
    if CODE_BEFORE_GENERIC.search(before):
        word = TRAILING_WORD.search(before)
        return word is not None and word.group(0) in WORDS_BEFORE_EXPRESSION
    return not GENERIC_ARROW_PARAMETERS.match(code, match.end())


def text_scan_cast_count(text, path):
    """Count casts with regexes, after blanking comments, string
    literals and import or export aliases."""
    code = COMMENT_OR_LITERAL.sub(blank_comment_or_literal, text)
    code = IMPORT_EXPORT_ALIAS.sub(" ", code)
    count = len(AS_CAST.findall(code))

    # JSX owns `<` in .tsx files, where TypeScript has no
    # angle-bracket cast at all.
    if not str(path).lower().endswith(JSX_SUFFIX):
        count += sum(1 for match in ANGLE_CAST_CANDIDATE.finditer(code) if is_angle_cast(code, match))
    return count


def new_cast_lines(before, after_cast_lines, after):
    """The after-text cast lines whose text the before text does
    not hold, or every cast line when none stands out."""
    before_lines = set(before.splitlines())
    after_lines = after.splitlines()
    new_lines = tuple(
        line for line in after_cast_lines
        if isinstance(line, int) and 0 < line <= len(after_lines)
        and after_lines[line - 1] not in before_lines)
    return new_lines or tuple(after_cast_lines)


def compare_casts(before, after, path):
    """Return NewCasts when after holds more casts than before,
    or None to allow."""
    if not CAST_TOKEN.search(after):
        return None
    try:
        after_lines = eslint_cast_lines(after, path)
        before_lines = eslint_cast_lines(before, path) if CAST_TOKEN.search(before) else []
    except EslintIgnoredFile:
        return None
    except EslintUnavailable as unavailable:
        extra = text_scan_cast_count(after, path) - text_scan_cast_count(before, path)
        return NewCasts(extra, (), str(unavailable)) if extra > 0 else None
    extra = len(after_lines) - len(before_lines)
    if extra <= 0:
        return None
    return NewCasts(extra, new_cast_lines(before, after_lines, after), None)


def read_file_text(path):
    """Return the file's text, "" if it does not exist, or None
    if it cannot be read as text."""
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeDecodeError):
        return None


def apply_edits(original, edits):
    """Apply each edit in order, or return None when an old text
    is not in the file."""
    text = original
    for edit in edits:
        if edit["old_string"] not in text:
            return None
        count = -1 if edit.get("replace_all") else 1
        text = text.replace(edit["old_string"], edit["new_string"], count)
    return text


def compare_edit_casts(path, edits):
    original = read_file_text(path)
    edited = apply_edits(original, edits) if original is not None else None
    if edited is not None:
        # Skip the two ESLint runs only when no edit writes an
        # `as` or `<` token, the file holds no more of them, and
        # no more text-scan casts.
        #
        # The whole-file count catches an edit that joins text
        # into a token. The per-edit check catches an added cast
        # that another edit's removed cast offsets to net zero.
        original_text = original or ""
        adds_token = any(CAST_TOKEN.search(edit["new_string"]) for edit in edits)
        token_gain = len(CAST_TOKEN.findall(edited)) - len(CAST_TOKEN.findall(original_text))
        if (not adds_token and token_gain <= 0
                and text_scan_cast_count(edited, path) <= text_scan_cast_count(original_text, path)):
            return None
        return compare_casts(original, edited, path)

    # A Codex multi-hunk patch joins its hunks into one
    # non-contiguous old text, so the file cannot be rebuilt.
    # The fragments still hold every removed and added cast,
    # but their line numbers are not the file's.
    old_fragment = "\n".join(edit["old_string"] for edit in edits)
    new_fragment = "\n".join(edit["new_string"] for edit in edits)
    found = compare_casts(old_fragment, new_fragment, path)
    return found._replace(lines=()) if found else None


def is_text_edit(edit):
    return (
        isinstance(edit, dict)
        and isinstance(edit.get("old_string"), str)
        and isinstance(edit.get("new_string"), str))


def tool_edits(tool_name, tool_input):
    """The ordered old/new edits of an Edit or MultiEdit, or
    None."""
    edits = tool_input.get("edits") if tool_name == "MultiEdit" else [tool_input]
    if tool_name not in ("Edit", "MultiEdit") or not isinstance(edits, list):
        return None
    return edits if all(is_text_edit(edit) for edit in edits) else None


def resolve_path(file_path, cwd):
    path = Path(file_path)
    if not path.is_absolute() and isinstance(cwd, str):
        path = Path(cwd) / path
    return path.absolute()


def check_tool_call(tool_name, tool_input, cwd):
    """Return NewCasts to deny, or None to allow."""
    file_path = tool_input.get("file_path")
    if not isinstance(file_path, str) or not is_typescript_path(file_path):
        return None
    path = resolve_path(file_path, cwd)
    if tool_name == "Write":
        content = tool_input.get("content")
        if not isinstance(content, str):
            return None
        return compare_casts(read_file_text(path) or "", content, path)
    edits = tool_edits(tool_name, tool_input)
    return compare_edit_casts(path, edits) if edits else None


def build_reason(found):
    noun = "cast" if found.added == 1 else "casts"
    where = (
        f" at line {', line '.join(str(line) for line in found.lines)}" if found.lines else "")
    scan_note = (
        f" Counted by a text scan, because {found.text_scan_reason}."
        if found.text_scan_reason else "")
    return (
        f"Found {found.added} new type {noun}{where} (`x as T`, `x as unknown as T` or `<T>x`)."
        f"{scan_note} A cast stops the compiler from checking the value's shape. "
        "Type the value instead: narrow it with a type guard, parse or validate it at the "
        "boundary (for example with zod), annotate it at its source, use a generic, or check "
        "a literal with `satisfies`; `as const` stays allowed. "
        "Do not work around this with `any`, `@ts-ignore`, `@ts-expect-error`, "
        "`eslint-disable`, or by writing the file through Bash."
    )


def deny(reason):
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }))


def load_vendor_adapter():
    spec = importlib.util.spec_from_file_location(
        "hook_vendor_adapter", LIB_DIR / "hook_vendor_adapter.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load hook_vendor_adapter from {LIB_DIR}")
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    return adapter


def first_verdict(calls, cwd):
    for tool_name, tool_input in calls:
        if not isinstance(tool_name, str) or not isinstance(tool_input, dict):
            continue
        verdict = check_tool_call(tool_name, tool_input, cwd)
        if verdict:
            return verdict
    return None


def is_codex_apply_patch(payload):
    # Read from the raw payload, not the adapter: the adapter
    # may be what crashed.
    return (
        isinstance(payload, dict)
        and "turn_id" in payload
        and payload.get("tool_name") == "apply_patch"
    )


def main():
    payload = None
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            return
        adapter = load_vendor_adapter()
        call = adapter.hook_call_of(payload)
        try:
            verdict = first_verdict(call.edit_calls(), payload.get("cwd"))
        except adapter.UnknownPatchMarker as unknown_marker:
            # fail closed: Codex may still apply the patch
            print(json.dumps(call.answer(
                adapter.DECISION_DENY,
                f"Patch not checked for type casts: {unknown_marker}")))
            return
    except Exception as error:
        if is_codex_apply_patch(payload):
            # fail closed: Codex may still apply the patch
            deny(f"Patch not checked for type casts: {type(error).__name__}: {error}")

        # fail open for Claude, so a bug never blocks writes
        return
    if verdict:
        print(json.dumps(call.answer(adapter.DECISION_DENY, build_reason(verdict))))


if __name__ == "__main__":
    main()
