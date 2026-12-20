"""Counts the unused imports and variables in one file.

Each language's tool ignores the repo's own config and its
inline disable comments, so a repo cannot hide unused code.
Go has no entry: its compiler already rejects unused code.

A name starting with `_` is unused on purpose and is no finding:
ruff and shellcheck skip it by default, ESLint by its options.
"""

import json
import re
from pathlib import Path

from quality_metrics.eslint_flat_config import (
    JAVASCRIPT_UNUSED_RULE,
    TYPESCRIPT_UNUSED_RULE,
    eslint_flat_config,
)
from quality_metrics.functions import measurement
from quality_metrics.node_tools_install import NODE_TOOLS, NODE_TOOLS_BIN
from quality_metrics.tools import ToolError, run_bounded

METRIC = "unused_code"
UNUSED_CODE_LIMIT = 0
ESLINT = NODE_TOOLS_BIN / "eslint"
RUFF = "ruff@0.17.5"
RUFF_RULES = ("F401", "F841")

# The first quoted word of a tool's message names the variable.
QUOTED_NAME = re.compile(r"[`'\"]([^`'\"]+)[`'\"]")
FIRST_WORD = re.compile(r"(\S+)")


def _name_in(message, pattern=QUOTED_NAME):
    found = pattern.search(message)
    return found.group(1) if found else message


def _json_output(command, cwd=None):
    """Parse a linter's JSON; a linter exits 1 when it finds
    something, so only unparsable output is a failure."""
    result = run_bounded(command, cwd=cwd)
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as error:
        detail = result.stderr.strip() or result.stdout.strip()
        raise ToolError(f"{' '.join(command)} gave no JSON: {detail}") from error


def _ruff_findings(path):
    command = [
        "uvx", RUFF, "check", "--isolated", "--ignore-noqa",
        "--select", ",".join(RUFF_RULES), "--output-format", "json", str(path),
    ]
    entries = _json_output(command)
    for entry in entries:
        # Only the selected rules are findings; a syntax error
        # comes back as another code, or none in older ruff.
        if entry["code"] not in RUFF_RULES:
            raise ToolError(f"ruff could not parse {path}: {entry['message']}")
    return [
        {"line": entry["location"]["row"], "rule": entry["code"],
         "name": _name_in(entry["message"])}
        for entry in entries
    ]


def eslint_messages(rule, path):
    """The messages ESLint gives `path` under `rule` alone,
    with the repo's own config and inline disable
    comments ignored.

    Raises ToolError when eslint is missing, crashes, skips the
    file or cannot parse it.
    """

    # Run from the filesystem root, so eslint's default
    # ignore of node_modules sees the file's whole path.
    #
    # The path goes absolute, because a relative one would
    # then resolve against / instead of the caller's cwd.
    try:
        with eslint_flat_config(rule=rule, node_tools=NODE_TOOLS) as config:
            command = [
                str(ESLINT), "-c", str(config), "--no-inline-config",
                "-f", "json", str(Path(path).absolute()),
            ]
            file_results = _json_output(command, cwd="/")
    except OSError as error:
        raise ToolError(f"could not lint {path} with ESLint: {error}") from error
    messages = []
    for file_result in file_results:
        for message in file_result["messages"]:
            if message["ruleId"] is None:
                raise ToolError(f"eslint could not lint the file: {message['message']}")
            messages.append(message)
    return messages


def _eslint_findings(rule, path):
    return [
        {"line": message["line"], "rule": message["ruleId"],
         "name": _name_in(message["message"])}
        for message in eslint_messages(rule, path)
    ]


def _javascript_findings(path):
    return _eslint_findings(JAVASCRIPT_UNUSED_RULE, path)


def _typescript_findings(path):
    return _eslint_findings(TYPESCRIPT_UNUSED_RULE, path)


def _bash_findings(path):
    command = [
        "shellcheck", "--norc", "--include=SC2034", "-f", "json", str(path),
    ]
    return [
        {"line": entry["line"], "rule": f"SC{entry['code']}",
         "name": _name_in(entry["message"], FIRST_WORD)}
        for entry in _json_output(command)
    ]


FINDERS = {
    "python": _ruff_findings,
    "js": _javascript_findings,
    "ts": _typescript_findings,
    "bash": _bash_findings,
}


def measure_unused_code(target):
    """The file's `unused_code` record, with each finding's
    line, rule and name; a language with no finder gives none.

    Raises ToolError when the tool is missing, crashes or skips
    the file.
    """
    finder = FINDERS.get(target.language)
    if finder is None:
        return []
    findings = finder(target.path)
    record = measurement(target, METRIC, len(findings), UNUSED_CODE_LIMIT)
    record["findings"] = findings
    return [record]
