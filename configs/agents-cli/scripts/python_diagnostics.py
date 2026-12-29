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
    return list(zip(scopes, lines))


def corresponding_lines(*, before: bytes, after: bytes) -> dict[int, int]:
    try:
        previous = scoped_lines(before)
        current = scoped_lines(after)
    except (SyntaxError, ValueError, RecursionError):
        return {}
    blocks = SequenceMatcher(None, previous, current, autojunk=False).get_matching_blocks()
    return {
        block.b + offset: block.a + offset
        for block in blocks
        for offset in range(1, block.size + 1)
    }
