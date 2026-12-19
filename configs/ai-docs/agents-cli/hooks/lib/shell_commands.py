import json
import re
import subprocess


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

    # Only single quotes keep the shell from reading a $ or a
    # backtick, so any other part holding one stays unreadable.
    if strict and any(part["Type"] != "SglQuoted" and re.search(r"[$`]", raw_word(part, source)) for part in parts):
        return None
    return "".join(part_value(part) for part in parts)


def has_command_substitution(tree):
    pending = [tree]
    while pending:
        node = pending.pop()
        if isinstance(node, list):
            pending.extend(node)
        elif isinstance(node, dict):
            if node.get("Type") == "CmdSubst":
                return True
            pending.extend(node.values())
    return False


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
