"""Finds the lines a jest or vitest `describe` callback starts
on.

lizard reports such a callback as an `(anonymous)` function that
starts on the line its body's `{` opens.
A callback starts a describe there when that `{` is the last
bracket still open at the end of the line, and the bracket under
it is the `(` of a call to `describe`, `describe.each(...)`,
`describe.skip` and the like.

Strings and comments are blanked first, so their brackets never
count. A regex literal is not, so an unbalanced bracket inside
one can hide a describe callback from this check.
"""

import re
from dataclasses import dataclass

# Line comments, block comments, and quoted or template strings.
NON_CODE_PATTERN = re.compile(
    r"//[^\n]*|/\*.*?\*/"
    r"""|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`""",
    re.DOTALL,
)

# The dotted name a call's `(` follows, such as `describe.skip`.
CALLEE_PATTERN = re.compile(r"[\w$.]+$")

# jest's focused and skipped aliases `fdescribe` and `xdescribe`
# count too.
DESCRIBE_CALLEE_PATTERN = re.compile(r"^[fx]?describe(\.|$)")

# A callee name longer than this is not looked back past.
CALLEE_LOOKBACK = 128

OPENING_BRACKETS = "([{"
CLOSING_BRACKETS = ")]}"


@dataclass(frozen=True)
class OpenBracket:
    """A bracket still open, the line it opened on, and for a
    `(` the name of the call it opens."""

    char: str
    line: int
    callee: str


def describe_callback_start_lines(text):
    """The set of 1-based lines a `describe` callback starts
    on."""
    code = NON_CODE_PATTERN.sub(_blanked, text)
    open_brackets = []
    last_closed_callee = ""
    start_lines = set()
    line = 1
    for index, char in enumerate(code):
        if char == "\n":
            if _ends_on_describe_callback_head(open_brackets, line):
                start_lines.add(line)
            line += 1
        elif char in OPENING_BRACKETS:
            callee = _callee_before(code, index, last_closed_callee) if char == "(" else ""
            open_brackets.append(OpenBracket(char, line, callee))
        elif char in CLOSING_BRACKETS and open_brackets:
            last_closed_callee = open_brackets.pop().callee
    return start_lines


def _blanked(match):
    """The match with every character but a newline turned into
    a space, so line numbers and offsets hold."""
    return re.sub(r"[^\n]", " ", match.group(0))


def _callee_before(code, index, last_closed_callee):
    """The name of the call whose `(` sits at `index`.

    A `(` right after a `)` calls what that call returned, as in
    `describe.each(table)(...)`, so it takes that call's name.
    """
    end = index
    while end > 0 and code[end - 1].isspace():
        end -= 1
    if end > 0 and code[end - 1] == ")":
        return last_closed_callee
    match = CALLEE_PATTERN.search(code[max(0, end - CALLEE_LOOKBACK):end])
    return match.group(0) if match else ""


def _ends_on_describe_callback_head(open_brackets, line):
    if len(open_brackets) < 2:
        return False
    body, call = open_brackets[-1], open_brackets[-2]
    opens_body_here = body.char == "{" and body.line == line
    return (
        opens_body_here
        and call.char == "("
        and DESCRIBE_CALLEE_PATTERN.match(call.callee) is not None
    )
