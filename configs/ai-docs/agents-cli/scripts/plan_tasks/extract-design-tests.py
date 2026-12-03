#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import re
import runpy
import sys
from dataclasses import dataclass
from pathlib import Path


PLAN_SECTION = runpy.run_path(str(Path(__file__).resolve().parent / "plan-section.py"))
PlanSectionError = PLAN_SECTION["PlanSectionError"]
TOGGLE_FENCE = PLAN_SECTION["FENCES"]["toggle_fence"]
FENCE_MARKERS = PLAN_SECTION["FENCES"]["FENCE_MARKERS"]
FENCE_CLOSER_WHITESPACE = PLAN_SECTION["FENCE_CLOSER_WHITESPACE"]

USAGE = "usage: extract-design-tests.py [--pairs|--annotations] <plan-path>"

# The C locale's [[:space:]] without the newline a line never holds.
BLANK_CHARACTERS = " \t\v\f\r"
SECTION_PREFIX = "## "
DESIGN_HEADING = re.compile(r"## Test Design[ \t\v\f\r]*")
DESCRIBE_CALL = re.compile(r'describe\("(?P<name>[^"]*)"')
TEST_CLASSES = {
    "// Happy cases": "happy",
    "// Corner cases": "corner",
    "// Failure scenarios": "failure",
}

# An it.each(cases)( line whose "Title" wraps onto the next line.
EACH_OPENER = re.compile(r"it\.each\(.*\)\([ \t\v\f\r]*$")
WRAPPED_TITLE = re.compile(r'[ \t\v\f\r]*"(?P<title>[^"]*)"')

# Tried in order: the greedy ".*" lands on the last ')("', so a
# cases expression that itself calls a function still yields the
# title, and the cases-less it.each("Title") form comes after it
# so a cases expression that is itself a string is never read as
# the title. Each title match ends at the closing quote, so
# one-argument and two-argument calls read alike.
TITLE_CALLS = (
    re.compile(r'it\.each\(.*\)\("(?P<title>[^"]*)"'),
    re.compile(r'it\.each\("(?P<title>[^"]*)"'),
    re.compile(r'it\("(?P<title>[^"]*)"'),
)
AC_TOKEN = re.compile(r"AC-[0-9]+")
TASK_TOKEN = re.compile(r"T[0-9]+")


@dataclass(frozen=True)
class DesignRow:
    line_number: int
    title: str
    breadcrumb: str
    acs: list
    task_tokens: list


def main(args):
    if args in (["-h"], ["--help"]):
        print_help()
        return 0

    mode = args[0] if args and args[0] in ROW_FORMATS else None
    if mode:
        args = args[1:]
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2

    plan_file = args[0]
    try:
        rows = read_design_rows(plan_file)
    except PlanSectionError as error:
        if error.message:
            PLAN_SECTION["write_error"](error.message)
        return error.status

    if not rows:
        PLAN_SECTION["write_error"](
            "error: no it(\"...\") or it.each titles found in the '## Test Design'"
            f" section of {plan_file}"
        )
        return 1

    format_row = ROW_FORMATS[mode] if mode else breadcrumb_row
    output = "".join(format_row(row) + "\n" for row in rows)
    sys.stdout.buffer.write(output.encode("latin-1"))
    return 0


def read_design_rows(plan_file):
    """Return one DesignRow per it() or it.each() title in the
    plan's "## Test Design" section, or raise PlanSectionError
    for an unreadable plan or an unclosed fence."""
    _, lines = PLAN_SECTION["read_fenced_plan"](plan_file)
    reader = DesignRowReader()
    rows = (reader.read_line(number, text) for number, text in design_lines(lines))
    return [row for row in rows if row]


def design_lines(lines):
    """Yield (line number, text) for each Test Design line.

    Its it() rows conventionally sit inside one big fence, so
    fenced lines stay readable; the fence state only keeps a
    quoted "## " sample from ending the section early. A fence
    marker line is never a row.
    """
    in_fence, fence_char, fence_len = False, "", 0
    in_design = False
    for number, text in enumerate(lines, start=1):
        in_fence, fence_char, fence_len = TOGGLE_FENCE(
            text, in_fence, fence_char, fence_len, closing_whitespace=FENCE_CLOSER_WHITESPACE
        )
        is_heading = not in_fence and text.startswith(SECTION_PREFIX)
        if is_heading and in_design:
            return
        if is_heading:
            in_design = bool(DESIGN_HEADING.fullmatch(text))
        elif in_design and not text.startswith(FENCE_MARKERS):
            yield number, text


class DesignRowReader:
    """The describe() name and the class comment above each
    title, which make up its breadcrumb."""

    def __init__(self):
        self.describe = ""
        self.test_class = ""
        self.is_title_wrapped = False

    def read_line(self, number, text):
        describe = DESCRIBE_CALL.search(text)
        if describe:
            self.describe, self.test_class = describe.group("name"), ""
            return None
        test_class = TEST_CLASSES.get(text.strip(BLANK_CHARACTERS))
        if test_class:
            self.test_class = test_class
            return None
        if EACH_OPENER.search(text):
            self.is_title_wrapped = True
            return None

        was_title_wrapped, self.is_title_wrapped = self.is_title_wrapped, False
        wrapped_title = WRAPPED_TITLE.match(text) if was_title_wrapped else None
        title = wrapped_title or find_title_call(text)
        if not title:
            return None
        return self.build_row(number, title=title.group("title"), rest=text[title.end():])

    def build_row(self, number, *, title, rest):
        crumbs = [self.describe, self.test_class, title] if self.test_class else [self.describe, title]
        # An annotation is the trailing "// AC-<n>... T<n>..." comment.
        _, _, comment = rest.partition("//")
        return DesignRow(
            line_number=number,
            title=title,
            breadcrumb=" > ".join(crumbs),
            acs=AC_TOKEN.findall(comment),
            task_tokens=TASK_TOKEN.findall(comment),
        )


def find_title_call(text):
    return next(filter(None, (call.search(text) for call in TITLE_CALLS)), None)


def breadcrumb_row(row):
    return row.breadcrumb


def pair_row(row):
    return f"{row.title}\t{row.breadcrumb}"


def annotation_row(row):
    return "\t".join([row.title, row.breadcrumb, " ".join(row.acs), " ".join(row.task_tokens)])


ROW_FORMATS = {"--pairs": pair_row, "--annotations": annotation_row}


def print_help():
    print("""extract-design-tests.py - list a plan's Test Design test titles

Usage:
  read-plan-tasks design-tests [--pairs|--annotations] <plan-path>
  extract-design-tests.py [--pairs|--annotations] <plan-path>

Reads every it("Title"), it.each(cases)("Title") and it.each("Title")
line of the "## Test Design" section. Each breadcrumb joins the
describe() name, the nearest "// Happy cases", "// Corner cases" or
"// Failure scenarios" comment, and the title with " > ".

stdin: unused
stdout: one breadcrumb per title; with --pairs, title TAB breadcrumb;
  with --annotations, title TAB breadcrumb TAB AC tokens TAB T tokens,
  read from the line's trailing "// AC-<n> T<n>" comment
exit: 0 titles printed, 1 no Test Design section or no title in it,
  2 usage error, unreadable plan, or an unclosed code fence""")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
