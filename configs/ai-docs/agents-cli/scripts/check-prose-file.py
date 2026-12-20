#!/usr/bin/env python3
import importlib.util
import io
import os
import runpy
import shlex
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

VIOLATION_THRESHOLD = 10
SCOPES = ("--worktree", "--candidate")
EDITED_LINES_VARIABLE = "DOC_STANDARDS_EDITED_LINES"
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
USAGE = "Usage: check-prose-file.py --worktree|--candidate FILE [edited-line-numbers]\n"


def markdown_extensions(hooks_lib_dir):
    """The markdown extensions the shared hooks list names,
    or an empty set when the list module is absent or
    unreadable."""
    list_path = hooks_lib_dir / "prose_format_extensions.py"
    spec = importlib.util.spec_from_file_location("prose_format_extensions", list_path)
    if spec is None or spec.loader is None:
        return set()
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except OSError:
        return set()
    return set(module.MARKDOWN_EXTENSIONS)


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
    if not path or not os.path.isdir(path):
        return None
    return os.path.realpath(path)


def temp_roots():
    """Physical system temp directories. An unset, empty or
    root TMPDIR adds none, since "/" would exempt every file."""
    roots = [physical_directory(root) for root in ("/tmp", "/private/tmp", os.environ.get("TMPDIR", ""))]
    return [root for root in roots if root and root != "/"]


def is_ephemeral_temp_file(file_path, scope, inside_work_tree):
    """True for a file under a temp directory and outside every
    git work tree: throwaway scratch the standards skip. A
    candidate copy into the checkout needs verifying before its
    scratch source disappears, so it is never skipped."""
    if scope == "--candidate" or os.environ.get("CLAUDE_PROSE_FORMAT_CHECK_SCRATCH") == "1":
        return False
    file_dir = os.path.dirname(file_path) or "."
    if inside_work_tree:
        return False
    physical_dir = physical_directory(file_dir)
    if physical_dir is None:
        return False
    return any(physical_dir == root or physical_dir.startswith(root + "/") for root in temp_roots())


def fields_of(line):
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


def is_python_checker(checker):
    try:
        with checker.open("rb") as source:
            return source.readline() == b"#!/usr/bin/env python3\n"
    except OSError:
        return False


def set_edited_lines(value):
    if value is None:
        os.environ.pop(EDITED_LINES_VARIABLE, None)
    else:
        os.environ[EDITED_LINES_VARIABLE] = value


def run_python_checker_status(arguments, env, output, changed_line_scope):
    try:
        sys.argv = arguments
        set_edited_lines(env.get(EDITED_LINES_VARIABLE))
        with redirect_stdout(output), redirect_stderr(io.StringIO()):
            runpy.run_path(arguments[0], run_name="__main__", init_globals={"changed_line_scope": changed_line_scope})
            return 0
    except SystemExit as error:
        return error.code
    except Exception:
        if changed_line_scope is not None:
            changed_line_scope.clear()
        return 1


def run_python_checker(arguments, env, changed_line_scope=None):
    original_argv = sys.argv
    original_edited_lines = os.environ.get(EDITED_LINES_VARIABLE)
    output = io.StringIO()
    try:
        status = run_python_checker_status(arguments, env, output, changed_line_scope)
    finally:
        sys.argv = original_argv
        set_edited_lines(original_edited_lines)
    if status not in (0, 1) and changed_line_scope is not None:
        changed_line_scope.clear()
    return output.getvalue() if status == 1 else None


def run_subprocess_checker(arguments, env, changed_line_scope):
    if changed_line_scope is not None:
        changed_line_scope.clear()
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


def run_checker(checker, scope_flag, file_path, env, changed_line_scope=None):
    arguments = [str(checker)]
    if scope_flag:
        arguments.append(scope_flag)
    if file_path.startswith("-"):
        arguments.append("--")
    arguments.append(file_path)
    if is_python_checker(checker):
        return run_python_checker(arguments, env, changed_line_scope)
    return run_subprocess_checker(arguments, env, changed_line_scope)


def collect_rows(doc_scripts_dir, scope_flag, file_path, env):
    rows = []
    hit_checkers = []
    changed_line_scope = {} if scope_flag == "--changed-only" else None
    for name in CHECKER_NAMES:
        checker = doc_scripts_dir / name
        if not os.access(checker, os.X_OK):
            continue
        output = run_checker(checker, scope_flag, file_path, env, changed_line_scope)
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
    if not os.path.isfile(file_path):
        return 0
    inside_work_tree = in_work_tree(os.path.dirname(file_path) or ".")
    if is_ephemeral_temp_file(file_path, scope, inside_work_tree):
        return 0

    # tasklist.md bodies are TaskGet text kept verbatim by the
    # sweeper, so no edit may fix them. Exact basename only.
    if os.path.basename(file_path) == "tasklist.md":
        return 0

    # Outside a work tree there is no baseline, so every line
    # is this write's own and the whole file is the honest
    # scope.
    scope_flag = "" if scope == "--candidate" else "--changed-only"
    if not inside_work_tree:
        scope_flag = ""
    rows, hit_checkers = collect_rows(doc_scripts_dir, scope_flag, file_path, env)
    if not rows:
        return 0
    sys.stderr.write(build_report(file_path, rows, hit_checkers, scope_flag))
    return 2


def has_markdown_extension(file_path, extensions):
    extension = file_path.rsplit(".", 1)[-1].lower()
    return extension in extensions


def print_help():
    sys.stdout.write(f"""check-prose-file.py - check one markdown file's prose format

{USAGE}
--worktree   Check only the lines git shows as changed;
             skip a scratch file under system temp.
--candidate  Check the whole file, even under system temp.
edited-line-numbers  Space-separated line numbers to check.

stderr: the report, with the rules to follow
exit: 0 clean or skipped, 2 findings or bad input
""")


def main(argv):
    if argv in (["--help"], ["-h"]):
        print_help()
        return 0
    if not 2 <= len(argv) <= 3 or argv[0] not in SCOPES:
        sys.stderr.write(USAGE)
        return 2
    scope, file_path = argv[0], argv[1]
    env = {key: value for key, value in os.environ.items() if key != EDITED_LINES_VARIABLE}
    if len(argv) == 3 and argv[2]:
        env[EDITED_LINES_VARIABLE] = argv[2]
    script_dir = Path(__file__).resolve().parent
    extensions = markdown_extensions(script_dir.parent / "hooks" / "lib")
    if not has_markdown_extension(file_path, extensions):
        return 0
    return check_file(file_path, scope, script_dir.parent / "tools" / "doc-format", env)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
