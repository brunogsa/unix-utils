import ast
from difflib import SequenceMatcher


def scoped_lines(source):
    lines = source.splitlines()
    scopes: list[tuple[tuple[str, str], ...]] = [()] * len(lines)
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.end_lineno:
            name = (type(node).__name__, node.name)
            for index in range(node.lineno - 1, node.end_lineno):
                scopes[index] += (name,)
    by_scope = {}
    for row, (scope, line) in enumerate(zip(scopes, lines), start=1):
        by_scope.setdefault(scope, {})[row] = line
    return by_scope


def corresponding_lines(*, before: bytes, after: bytes) -> dict[int, int]:
    try:
        previous = scoped_lines(before)
        current = scoped_lines(after)
    except (SyntaxError, ValueError, RecursionError):
        return {}
    matches = {}
    for scope in previous.keys() & current.keys():
        old_rows, old_lines = zip(*previous[scope].items())
        new_rows, new_lines = zip(*current[scope].items())
        matcher = SequenceMatcher(None, old_lines, new_lines, autojunk=False)
        for block in matcher.get_matching_blocks():
            for offset in range(block.size):
                matches[new_rows[block.b + offset]] = old_rows[block.a + offset]
    return matches
