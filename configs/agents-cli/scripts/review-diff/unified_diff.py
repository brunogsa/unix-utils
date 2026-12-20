import re
import sys


DEV_NULL = b"/dev/null"
QUOTED_NAME = re.compile(rb'"(?:[^"\\]|\\.)*"', re.DOTALL)
ESCAPE = re.compile(rb"\\([0-3][0-7]{2}|.)", re.DOTALL)
CONTROL_BYTE = re.compile(rb"[\x00-\x1f\x7f]")
C_ESCAPES ={b"a": b"\a", b"b": b"\b", b"t": b"\t", b"n": b"\n", b"v": b"\v", b"f": b"\f", b"r": b"\r"}


def read_diff(source):
    if source == "-":
        return sys.stdin.buffer.read()
    with open(source, "rb") as diff_file:
        return diff_file.read()


def get_unescaped_byte(escape):
    code = escape[1]
    if len(code) == 3:
        return bytes([int(code, 8)])
    return C_ESCAPES.get(code, code)


def get_octal_escape(control_byte):
    """Re-escape a control byte so a path cannot start a new
    line in a list file."""
    return b"\\%03o" % control_byte.group()[0]


def get_unquoted_name(name):
    if not QUOTED_NAME.fullmatch(name):
        return name
    decoded = ESCAPE.sub(get_unescaped_byte, name[1:-1])
    return CONTROL_BYTE.sub(get_octal_escape, decoded)


def get_side_path(label, prefix):
    """Return the path a diff label names without its a/ or b/
    prefix, or None for /dev/null."""
    name = get_unquoted_name(label)
    if name == DEV_NULL:
        return None
    return name.removeprefix(prefix)


def get_name_pair(names, separator):
    """Split "<old><separator><new>" when an unquoted name may
    itself contain the separator.

    Git quotes a name only for control, quote, backslash or
    non-ASCII bytes, so a quoted name ends at its closing quote,
    an unchanged name splits at the midpoint, and any other pair
    splits at the last separator.
    """
    quoted = QUOTED_NAME.match(names)
    if quoted and names[quoted.end():].startswith(separator):
        return names[:quoted.end()], names[quoted.end() + len(separator):]
    if names.startswith(DEV_NULL + separator):
        return DEV_NULL, names[len(DEV_NULL + separator):]
    middle = (len(names) - len(separator)) // 2
    old, new = names[:middle], names[middle + len(separator):]
    is_same_name = names[middle:middle + len(separator)] == separator and old[2:] == new[2:]
    if is_same_name:
        return old, new
    old, _, new = names.rpartition(separator)
    return old, new
