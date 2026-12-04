#!/usr/bin/env python3
"""Run the prose-format checkers on one Markdown file.

Usage:
  check-prose-file.py --worktree|--candidate FILE [edited-lines]

The report goes to stderr and the exit status is 2 when any
checker found something, else 0. A checker that exits with
anything but 1 gives no signal and is never read as a finding.
"""

import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

VIOLATION_THRESHOLD = 10
SCOPES = ("--worktree", "--candidate")
CHECKER_NAMES = (
    "check-density.py",
    "check-hard-wrap.py",
    "check-bullet-gap.py",
    "check-bullet-structure.py",
)
DOC_FORMAT_POINTER_DIR = "~/unix-utils/configs/ai-docs/agents-cli/tools/doc-format"
LABEL_DESCRIPTIONS = {
    "density": "line over its cap (prose 512c/64w, bullet 256c/32w)",
    "hard-wrap": "paragraph split across physical lines",
    "bullet-gap": "bullet missing its blank line",
    "dangling-colon": "bullet ends in a colon but introduces no deeper item",
    "dangling-dash": "bullet ends in a dash and the next bullet continues its sentence",
    "staircase": "3+ single-child bullets, each a level deeper",
}
RULE_BLOCK = (
    "Prose: small paragraphs of 1-4 sentences, blank line between each.\n"
    "Bullets + sub-bullets: 1-2 sentences each.\n"
    "One paragraph = one physical line - never hard-wrap. Never drop information.\n"
    "Colon-ended bullet: nest the items it introduces under it, or end it with a period."
    " Single-child chain 3+ levels deep: flatten it into siblings under the shared parent.\n"
    "Dash-ended bullet whose next bullet continues its sentence: rewrite the pair as two"
    " full sentences, or rejoin them into one bullet. Before flattening a chain, rewrite"
    " as a full sentence any line that continues the sentence above it.\n"
    "Fix these by re-issuing Write/Edit with the corrected text. Never bypass this hook"
    " by writing or editing the file through Bash (sed, heredoc, redirect, tee, scripts).\n"
)
USAGE = "Usage: check-prose-file --worktree|--candidate FILE [edited-line-numbers]\n"


def markdown_extensions(hooks_lib_dir):
    """The extensions the shared shell list names, or an empty
    set when the list file is absent or unreadable."""
    try:
        text = (hooks_lib_dir / "prose-format-extensions.sh").read_text(encoding="utf-8")
    except OSError:
        return set()
    match = re.search(r"^PROSE_FORMAT_MARKDOWN_EXTENSIONS='([^']*)'", text, re.MULTILINE)
    return set(match.group(1).split()) if match else set()


def in_work_tree(directory):
    try:
        result = subprocess.run(
            ["git", "-C", directory, "rev-parse", "--is-inside-work-tree"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    except OSError:
        return False
    return result.returncode == 0


def physical_directory(path):
    """The resolved path of an existing directory, else None."""
    if not path or not os.path.isdir(path):
        return None
    return os.path.realpath(path)


def temp_roots():
    """Physical system temp directories. An unset, empty or
    root TMPDIR adds none, since "/" would exempt every file."""
    roots = [physical_directory(root) for root in ("/tmp", "/private/tmp", os.environ.get("TMPDIR", ""))]
    return [root for root in roots if root and root != "/"]


def is_ephemeral_temp_file(file_path, scope):
    """True for a file under a temp directory and outside every
    git work tree: throwaway scratch the standards skip. A
    candidate copy into the checkout needs verifying before its
    scratch source disappears, so it is never skipped."""
    if scope == "--candidate" or os.environ.get("CLAUDE_PROSE_FORMAT_CHECK_SCRATCH") == "1":
        return False
    file_dir = os.path.dirname(file_path) or "."
    if in_work_tree(file_dir):
        return False
    physical_dir = physical_directory(file_dir)
    if physical_dir is None:
        return False
    return any(physical_dir == root or physical_dir.startswith(root + "/") for root in temp_roots())


def fields_of(line):
    """The colon-separated fields of a checker output line, none
    for an empty line."""
    return line.split(":") if line else []


def density_row(fields):
    if len(fields) >= 3:
        return ("density", fields[0], f"{fields[1]}c/{fields[2]}w")
    return None


def hard_wrap_row(fields):
    return ("hard-wrap", fields[0], "") if fields else None


def bullet_gap_row(fields):
    if len(fields) >= 2:
        return ("bullet-gap", fields[0], fields[2] if len(fields) >= 3 else "")
    return None


def bullet_structure_row(fields):
    return (fields[1], fields[0], "") if len(fields) >= 2 else None


ROW_BUILDERS = {
    "check-density.py": density_row,
    "check-hard-wrap.py": hard_wrap_row,
    "check-bullet-gap.py": bullet_gap_row,
    "check-bullet-structure.py": bullet_structure_row,
}


def rows_from_output(builder, output):
    rows = []
    for line in output.splitlines():
        if line.startswith("== "):
            continue
        row = builder(fields_of(line))
        if row:
            rows.append(row)
    return rows


def run_checker(checker, scope_flag, file_path, env):
    """The checker's stdout when it exited 1, else None."""
    arguments = [str(checker)]
    if scope_flag:
        arguments.append(scope_flag)
    if file_path.startswith("-"):
        arguments.append("--")
    arguments.append(file_path)
    result = subprocess.run(
        arguments,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=env,
        check=False,
    )
    if result.returncode != 1:
        return None
    return result.stdout.decode("utf-8", errors="replace")


def collect_rows(doc_scripts_dir, scope_flag, file_path, env):
    """The violation rows and the checkers that hit."""
    rows = []
    hit_checkers = []
    for name in CHECKER_NAMES:
        checker = doc_scripts_dir / name
        if not os.access(checker, os.X_OK):
            continue
        output = run_checker(checker, scope_flag, file_path, env)
        if output is None:
            continue
        rows.extend(rows_from_output(ROW_BUILDERS[name], output))
        hit_checkers.append(name)
    return rows, hit_checkers


def labels_in_order(rows):
    return list(dict.fromkeys(label for label, _, _ in rows))


def counts_report(rows, labels, hit_checkers, scope_flag, file_path):
    width = max(len(label) for label in labels)
    lines = []
    for label in labels:
        count = sum(1 for row in rows if row[0] == label)
        description = LABEL_DESCRIPTIONS.get(label, "")
        lines.append(f"  {label:<{width + 2}} {count:3d}  {description}\n")
    text = "".join(lines) + "\n" + RULE_BLOCK + "\n"
    name_width = max(len(name) for name in hit_checkers)
    extra_flag = "-- " if file_path.startswith("-") else ""
    flag_prefix = f"{scope_flag} " if scope_flag else ""
    quoted_path = shlex.quote(file_path)
    for name in hit_checkers:
        text += f"  {DOC_FORMAT_POINTER_DIR}/{name:<{name_width}}   {flag_prefix}{extra_flag}{quoted_path}\n"
    return text


def line_report(rows, labels):
    width = max(len(label) for label in labels)
    lines = []
    for label in labels:
        entries = [_entry_text(row) for row in rows if row[0] == label]
        lines.append(f"  {label:<{width + 2}} {', '.join(entries)}\n")
    return "".join(lines) + "\n" + RULE_BLOCK


def _entry_text(row):
    label, line, detail = row
    if label == "density" and detail:
        return f"L{line} {detail}"
    return f"L{line}"


def build_report(file_path, rows, hit_checkers, scope_flag):
    total = len(rows)
    plural = "" if total == 1 else "s"
    header = f"prose-format: {os.path.basename(file_path)} - {total} violation{plural}\n\n"
    labels = labels_in_order(rows)
    if total > VIOLATION_THRESHOLD:
        return header + counts_report(rows, labels, hit_checkers, scope_flag, file_path)
    return header + line_report(rows, labels)


def check_file(file_path, scope, doc_scripts_dir, env):
    """Print the report on stderr and return 2 when a checker
    found anything, else 0."""
    if not os.path.isfile(file_path) or is_ephemeral_temp_file(file_path, scope):
        return 0

    # tasklist.md bodies are TaskGet text kept verbatim by the
    # sweeper, so no edit may fix them. Exact basename only.
    if os.path.basename(file_path) == "tasklist.md":
        return 0

    # Outside a work tree there is no baseline, so every line
    # is this write's own and the whole file is the honest
    # scope. The file's own directory decides it, never the
    # caller's cwd.
    scope_flag = "" if scope == "--candidate" else "--changed-only"
    if not in_work_tree(os.path.dirname(file_path) or "."):
        scope_flag = ""
    rows, hit_checkers = collect_rows(doc_scripts_dir, scope_flag, file_path, env)
    if not rows:
        return 0
    sys.stderr.write(build_report(file_path, rows, hit_checkers, scope_flag))
    return 2


def has_markdown_extension(file_path, extensions):
    extension = file_path.rsplit(".", 1)[-1].lower()
    return extension in extensions


def main(argv):
    if not 2 <= len(argv) <= 3 or argv[0] not in SCOPES:
        sys.stderr.write(USAGE)
        return 2
    scope, file_path = argv[0], argv[1]
    env = {key: value for key, value in os.environ.items() if key != "DOC_STANDARDS_EDITED_LINES"}
    if len(argv) == 3 and argv[2]:
        env["DOC_STANDARDS_EDITED_LINES"] = argv[2]
    script_dir = Path(os.path.dirname(os.path.abspath(__file__)))
    extensions = markdown_extensions(script_dir.parent / "hooks" / "lib")
    if not has_markdown_extension(file_path, extensions):
        return 0
    return check_file(file_path, scope, script_dir.parent / "tools" / "doc-format", env)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
