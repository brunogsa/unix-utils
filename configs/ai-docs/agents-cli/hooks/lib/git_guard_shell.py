import json
import os
import re
import subprocess


EXECUTABLES = {"git", "git-hunk"}
ISOLATED_GIT_ENV = ("GIT_CONFIG_NOSYSTEM=1", "GIT_CONFIG_GLOBAL=/dev/null")
LEADING_GIT = re.compile(
    r"\A\s*(?:" + r"\s+".join(map(re.escape, ISOLATED_GIT_ENV)) + r"\s+)?"
    r"""(?:[^\s'"|;&<>()]+/)?(?:git|git-hunk)(?![ \t]*\()(?=$|[\s|;&<>])"""
)
WRAPPERS = {"command", "env", "exec", "nice", "nohup", "sudo", "time", "xargs"}
WRAPPERS_WITH_TERMINATOR = {"command", "env", "exec"}


def get_statements(command):
    for language in ("bash", "zsh"):
        try:
            result = subprocess.run(
                ["shfmt", "--to-json", f"-ln={language}"], input=command, text=True,
                capture_output=True, timeout=2, check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if result.returncode == 0:
            try:
                return json.loads(result.stdout)["Stmts"] or []
            except (ValueError, KeyError, TypeError):
                return None
    return None


def raw_word(word, source):
    return source[word["Pos"]["Offset"]:word["End"]["Offset"]].decode()


def is_static(part):
    kind = part["Type"]
    if kind == "DblQuoted":
        return not part.get("Dollar") and all(is_static(child) for child in part.get("Parts") or [])
    return kind == "Lit" or (kind == "SglQuoted" and not part.get("Dollar"))


def part_value(part, *, double_quoted=False):
    if part["Type"] == "DblQuoted":
        return "".join(part_value(child, double_quoted=True) for child in part.get("Parts") or [])
    value = part.get("Value", "")
    if part["Type"] == "SglQuoted":
        return value
    escape = r'\\([\\"$`])' if double_quoted else r"\\(.)"
    return re.sub(escape, r"\1", value, flags=re.S)


def literal(word, source, *, strict=False):
    parts = word.get("Parts") or []
    if not all(is_static(part) for part in parts):
        return None
    if strict and any(
        part["Type"] == "Lit" and re.search(r"[*?\[{]", re.sub(r"\\.", "", part.get("Value", ""), flags=re.S))
        for part in parts
    ):
        return None
    raw = raw_word(word, source)
    if strict and ("$" in raw or "`" in raw):
        return None
    return "".join(part_value(part) for part in parts)


def wrapper_operand(wrapper, remaining):
    operand = next(remaining, None)
    if operand == "--" and wrapper in WRAPPERS_WITH_TERMINATOR:
        operand = next(remaining, None)
    if wrapper == "env":
        while operand and re.match(r"^[A-Za-z_]\w*=", operand):
            operand = next(remaining, None)
    return operand


def executable(words, source):
    remaining = (literal(word, source) for word in words)
    name = next(remaining, None)
    while name and not name.startswith("-"):
        basename = os.path.basename(name)
        if basename in EXECUTABLES:
            return basename
        if basename not in WRAPPERS or os.path.dirname(name) not in ("", "/bin", "/usr/bin"):
            return None
        name = wrapper_operand(basename, remaining)
    return None


def call_nodes(tree):
    pending = [tree]
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(reversed(node))
        elif isinstance(node, dict):
            if node.get("Type") == "CallExpr":
                yield node
            pending.extend(reversed(list(node.values())))


def find_invocation(tree, source):
    for node in call_nodes(tree):
        found = executable(node.get("Args") or [], source)
        if found:
            return found
    return None


def chain_words(statements, source):
    if len(statements) != 1:
        return None
    pending = list(statements)
    calls = []
    while pending:
        statement = pending.pop()
        if any(statement.get(flag) for flag in ("Redirs", "Background", "Negated", "Coprocess", "Semicolon")):
            return None
        command = statement.get("Cmd") or {}
        if command.get("Type") == "BinaryCmd" and command.get("Op") == "&&":
            pending.extend((command["Y"], command["X"]))
            continue
        if command.get("Type") != "CallExpr":
            return None
        words = command.get("Args") or []
        if not words or raw_word(words[0], source) not in EXECUTABLES:
            return None
        assignments = [raw_word(assignment, source) for assignment in command.get("Assigns") or []]
        if assignments and tuple(assignments) != ISOLATED_GIT_ENV:
            return None
        calls.append(assignments + [literal(word, source, strict=True) for word in words])
    return calls
