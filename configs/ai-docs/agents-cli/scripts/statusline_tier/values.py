"""The jq and awk value semantics the segments rely on: jq's
null-tolerant field access and `//` alternative, its
numeric-only arithmetic, `jq -r` raw rendering, and awk's
string-to-number conversion."""

import json
import re

LARGEST_DOUBLE = 1.7976931348623157e308
AWK_NUMBER_PREFIX = re.compile(r"[ \t\n\r\f\v]*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)")


class JqError(Exception):
    """A jq program would have stopped with a runtime error
    here."""


def index(value, key):
    """jq `.key`: null passes through, an object looks the key
    up, anything else is an error."""
    if value is None:
        return None
    if isinstance(value, dict):
        return value.get(key)
    raise JqError(f"cannot index {type(value).__name__} with {key!r}")


def alt(value, default):
    """jq `value // default`: the default replaces null and
    false."""
    return default if value is None or value is False else value


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def require_number(value):
    if not is_number(value):
        raise JqError(f"{value!r} is not a number")
    try:
        return float(value)
    except OverflowError as error:
        raise JqError(f"{value!r} overflows a double") from error


def add(left, right):
    """jq `+` on numbers, where a null operand yields the
    other."""
    if left is None:
        return right
    if right is None:
        return left
    return require_number(left) + require_number(right)


def multiply(left, right):
    return require_number(left) * require_number(right)


def subtract(left, right):
    return require_number(left) - require_number(right)


def _infinity_as_largest_double(constant):
    if constant == "NaN":
        return None
    return LARGEST_DOUBLE if constant == "Infinity" else -LARGEST_DOUBLE


def parse_json_text(text):
    """One JSON document, as jq parses it, or JqError."""
    try:
        return json.loads(text, parse_constant=_infinity_as_largest_double)
    except (ValueError, RecursionError) as error:
        raise JqError(str(error)) from error


def render_raw(value):
    """`jq -r` output for one value, without its newline."""
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)) and value:
        return json.dumps(value, indent=2, ensure_ascii=False)
    return json.dumps(value, ensure_ascii=False)


def raw_field(document_text, *keys):
    """`jq -r '.a.b // empty'` captured by `$(...)`: the raw
    value with trailing newlines stripped, or None when the text
    is not JSON, a key cannot be indexed, or the value is null
    or false."""
    try:
        value = parse_json_text(document_text)
        for key in keys:
            value = index(value, key)
    except JqError:
        return None
    if alt(value, None) is None:
        return None
    return render_raw(value).rstrip("\n")


def awk_number(text):
    """awk's numeric value of a string: its leading decimal
    number, or 0 when it has none."""
    match = AWK_NUMBER_PREFIX.match(text)
    return 0.0 if match is None else float(match.group(1))
