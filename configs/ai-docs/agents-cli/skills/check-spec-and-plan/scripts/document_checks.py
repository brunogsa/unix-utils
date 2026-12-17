import sys


def read_first_heading_line(text):
    lines = text.lstrip().split("\n")
    if lines[0].strip() == "---":
        closing = next((index for index, line in enumerate(lines[1:], start=1) if line.strip() == "---"), None)
        if closing is not None:
            lines = lines[closing + 1:]
    return next((line for line in lines if line.strip()), "")


def bulleted(items):
    return [f"  - {item}" for item in items]


def write_stderr_lines(lines):
    sys.stderr.buffer.write("".join(line + "\n" for line in lines).encode("latin-1"))
