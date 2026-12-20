import ast
import collections
import os
import re

PYTHON_EXECUTABLE = re.compile(r"^python(?:[0-9]+(?:\.[0-9]+)?)?$")

INLINE_PROGRAM_FLAGS = {"python": ("-c",), "node": ("-e", "--eval")}

STDIN_PROGRAM = "-"

OPEN_MODE_CHARACTERS_THAT_WRITE =set("wax+")

PATHLIB_MODULE = "pathlib"
PATHLIB_CONSTRUCTORS = ("Path", "PurePath", "PosixPath")
PATHLIB_WRITERS = ("write_text", "write_bytes")

NODE_FS_OBJECT = r"""(?:\bfs|require\(\s*['"](?:node:)?fs['"]\s*\))\s*\.\s*(?:writeFileSync|appendFileSync)\s*\("""
NODE_FS_WRITE_CALL = re.compile(NODE_FS_OBJECT)
NODE_FS_LITERAL_WRITE = re.compile(NODE_FS_OBJECT + r"""\s*(['"])([^'"\\$`]+)\1""")

CHANGE_DIRECTORY_CALL = "chdir"

NO_PROGRAM_WRITES = ([], False, False)

ProgramWrites = collections.namedtuple("ProgramWrites", "literal_paths has_unreadable_write changes_directory")


def get_program_language(exe):
    return "python" if PYTHON_EXECUTABLE.match(exe) else exe


def get_inline_program(language, script_arguments, stdin_bodies):
    for index, token in enumerate(script_arguments):
        if token in INLINE_PROGRAM_FLAGS[language]:
            return script_arguments[index + 1] if index + 1 < len(script_arguments) else None
        if token == STDIN_PROGRAM:
            break
        if not token.startswith("-"):
            # A script file, or a flag's argument such as `-m
            # <module>`, keeps the program off the command line.
            return None
    return stdin_bodies[0] if len(stdin_bodies) == 1 else None


def is_pathlib_constructor(function):
    if isinstance(function, ast.Name):
        return function.id in PATHLIB_CONSTRUCTORS
    return (isinstance(function, ast.Attribute)
            and function.attr in PATHLIB_CONSTRUCTORS
            and isinstance(function.value, ast.Name)
            and function.value.id == PATHLIB_MODULE)


def get_path_parts(node):
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return [node.left, node.right]
    if isinstance(node, ast.Call) and is_pathlib_constructor(node.func) and node.args and not node.keywords:
        return node.args
    return None


def get_literal_python_path(node, bindings):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return bindings.get(node.id)
    part_nodes = get_path_parts(node)
    if part_nodes is None:
        return None
    parts = []
    for part in part_nodes:
        literal_part = get_literal_python_path(part, bindings)
        if literal_part is None:
            return None
        parts.append(literal_part)
    return os.path.join(*parts)


def get_name_store_counts(tree):
    store_counts = collections.Counter()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            store_counts[node.id] += 1
    return store_counts


def get_bindings_of_names_assigned_once(tree):
    store_counts = get_name_store_counts(tree)
    bindings = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not isinstance(target, ast.Name) or store_counts[target.id] != 1:
            continue
        path = get_literal_python_path(node.value, {})
        if path is not None:
            bindings[target.id] = path
    return bindings


def get_open_path_expression(call):
    keywords = {keyword.arg: keyword.value for keyword in call.keywords}
    path = call.args[0] if call.args else keywords.get("file")
    mode = call.args[1] if len(call.args) > 1 else keywords.get("mode")
    if path is None or mode is None:
        return None
    is_read_only = (
        isinstance(mode, ast.Constant)
        and isinstance(mode.value, str)
        and not set(mode.value) & OPEN_MODE_CHARACTERS_THAT_WRITE
    )
    return None if is_read_only else path


def get_written_path_expression(call):
    function = call.func
    if isinstance(function, ast.Attribute) and function.attr in PATHLIB_WRITERS:
        return function.value
    if isinstance(function, ast.Name) and function.id == "open":
        return get_open_path_expression(call)
    return None


def get_python_writes(code):
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return [], False
    bindings = get_bindings_of_names_assigned_once(tree)
    calls = [node for node in ast.walk(tree) if isinstance(node, ast.Call)]
    path_expressions = [expression for expression in map(get_written_path_expression, calls) if expression is not None]
    written_paths = [get_literal_python_path(expression, bindings) for expression in path_expressions]
    literal_paths = [path for path in written_paths if path]
    return literal_paths, len(literal_paths) < len(written_paths)


def get_node_writes(code):
    literal_paths = [match.group(2) for match in NODE_FS_LITERAL_WRITE.finditer(code)]
    return literal_paths, len(literal_paths) < len(NODE_FS_WRITE_CALL.findall(code))


def interpreter_write_targets(exe, script_arguments, stdin_bodies):
    if exe is None:
        return NO_PROGRAM_WRITES
    language = get_program_language(exe)
    if language not in INLINE_PROGRAM_FLAGS:
        return NO_PROGRAM_WRITES
    arguments = [token for token in script_arguments if not token.startswith("<")]
    code = get_inline_program(language, arguments, stdin_bodies)
    if code is None:
        return NO_PROGRAM_WRITES
    literal_paths, has_unreadable_write = get_node_writes(code) if language == "node" else get_python_writes(code)
    return ProgramWrites(literal_paths, has_unreadable_write, CHANGE_DIRECTORY_CALL in code)
