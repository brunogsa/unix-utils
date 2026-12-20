"""Shared helpers for the check.py suites in this directory.

check.py always audits $HOME/.claude/agents, so a bare
checkout with no installed ~/.claude, or an unrelated edit in
the live agents dir, would flip these suites' assertions for
reasons unrelated to the gate under test. `build_fake_home`
gives each test a private HOME instead.
"""

import importlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

TESTS_DIR = Path(__file__).resolve().parent
CHECK_SCRIPT = TESTS_DIR.parent / "check.py"
AGENTS_CLI_DIR = TESTS_DIR.parents[3]
sys.path.insert(0, str(AGENTS_CLI_DIR / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
ORIGINAL_PATH = os.environ.get("PATH")
HELPER_SCRIPTS = (
    "check-agent-contract.py",
    "check-doc-format.py",
    "check-skill-boundaries.py",
)

MARKED_CLAUDE_MD = (
    "# Principles\n"
    "\n"
    "- [Instruction] Highlight every assumption you make.\n"
    "  - [Why] Unspoken assumptions silently drive the wrong outcome.\n"
)
BRIEF_CLAUDE_MD = (
    "# Principles\n\n- [Instruction] Be brief.\n  - [Why] Brevity saves tokens.\n"
)
REAL_SKILL_MD = (
    '---\nname: real-skill\ndescription: "Real."\n---\n\n- [Instruction] Do the thing.\n'
)
FILLER_WORDS_PER_LINE = 10


def build_fake_home(root):
    """A HOME under `root` holding empty agents/ and skills/
    dirs plus symlinks to this repo's tools and the three
    helper scripts check.py runs."""
    home = Path(root) / "home"
    claude = home / ".claude"
    for name in ("agents", "skills", "scripts"):
        (claude / name).mkdir(parents=True)
    (claude / "tools").symlink_to(AGENTS_CLI_DIR / "tools")
    for helper in HELPER_SCRIPTS:
        (claude / "scripts" / helper).symlink_to(AGENTS_CLI_DIR / "scripts" / helper)
    return home


def new_fixture(root, claude_md):
    """A repo tree with an empty skills/ dir and a CLAUDE.md
    holding `claude_md`."""
    fixture = Path(root) / "fixture"
    (fixture / "skills").mkdir(parents=True)
    (fixture / "CLAUDE.md").write_text(claude_md, encoding="utf-8")
    return fixture


def write_skill(fixture, name, content):
    """The written skills/<name>/SKILL.md path."""
    path = Path(fixture) / "skills" / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def write_skill_with_words(fixture, name, total_words, words_budget=None):
    """A SKILL.md whose whitespace-separated word count is
    exactly `total_words`, its filler wrapped 10 words per line
    so no line trips the density budget."""
    budget_line = f"words-budget: {words_budget}\n" if words_budget else ""
    header = f'---\nname: {name}\ndescription: "Demo skill."\n{budget_line}---\n'
    filler = ["filler"] * (total_words - len(header.split()))
    lines = [
        " ".join(filler[start : start + FILLER_WORDS_PER_LINE])
        for start in range(0, len(filler), FILLER_WORDS_PER_LINE)
    ]
    body = "".join(f"{line}\n" for line in lines)
    return write_skill(fixture, name, header + body)


def words_line(count):
    """One line of `count` repetitions of "word "."""
    return "word " * count + "\n"


def run_check(target, home):
    """check.py run against `target` under the given HOME,
    stdout and stderr kept apart."""
    return subprocess.run(
        [str(CHECK_SCRIPT), str(target)],
        env={**os.environ, "HOME": str(home)},
        capture_output=True,
        text=True,
    )


def run_density_cli(command, **kwargs):
    script = Path(command[0])
    expected = AGENTS_CLI_DIR / "scripts" / "check-doc-format.py"
    checker = AGENTS_CLI_DIR / "tools" / "doc-format" / "check-density.py"
    if script != Path.home() / ".claude" / "scripts" / expected.name or not script.is_symlink():
        return subprocess.run(command, **kwargs)
    if script.resolve() != expected or not os.access(script, os.R_OK | os.X_OK):
        return subprocess.run(command, **kwargs)
    if not os.access(checker, os.R_OK | os.X_OK):
        return subprocess.run(command, **kwargs)

    def run_checker(path, arguments):
        assert Path(path) == checker
        assert arguments == [str(checker), *command[2:]]
        result = run_python_cli(checker, *arguments[1:])
        sys.stdout.write(result.stdout)
        sys.stderr.write(result.stderr)
        raise SystemExit(result.returncode)

    with patch.object(os, "execv", run_checker):
        result = run_python_cli(script, *command[1:])
    return subprocess.CompletedProcess(command, result.returncode, result.stdout.encode(), result.stderr.encode())


def run_boundaries_cli(command):
    script = Path(command[1])
    expected = AGENTS_CLI_DIR / "scripts" / "check-skill-boundaries.py"
    if script != Path.home() / ".claude" / "scripts" / expected.name or not script.is_symlink():
        return subprocess.run(command)
    if script.resolve() != expected or not os.access(script, os.R_OK):
        return subprocess.run(command)
    if os.environ.get("PATH") != ORIGINAL_PATH or shutil.which("python3") is None:
        return subprocess.run(command)
    skills_dir = Path(command[2])
    if not skills_dir.is_dir() or any(skills_dir.rglob("*.py")):
        return subprocess.run(command)
    result = run_python_cli(script, command[2])
    with open(1, "wb", closefd=False) as stdout, open(2, "wb", closefd=False) as stderr:
        stdout.write(result.stdout.encode())
        stdout.flush()
        stderr.write(result.stderr.encode())
    return subprocess.CompletedProcess(command, result.returncode)


def run_helper_cli(command, **kwargs):
    if len(command) == 3 and command[0] == "python3" and not kwargs:
        return run_boundaries_cli(command)
    if command[1:2] == ["density"] and kwargs == {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE}:
        return run_density_cli(command, **kwargs)
    script = Path(command[0])
    expected = AGENTS_CLI_DIR / "scripts" / "check-agent-contract.py"
    if len(command) != 2 or kwargs != {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT}:
        return subprocess.run(command, **kwargs)
    if script.resolve() != expected or not os.access(script, os.R_OK | os.X_OK):
        return subprocess.run(command, **kwargs)
    result = run_python_cli(script, command[1], merge_stderr=True)
    return subprocess.CompletedProcess(command, result.returncode, result.stdout.encode(), None)


def run_check_in_process(target, home):
    boundary = SimpleNamespace(run=run_helper_cli, PIPE=subprocess.PIPE, STDOUT=subprocess.STDOUT)
    with patch.object(sys, "path", [str(CHECK_SCRIPT.parent), *sys.path]):
        external_checks = importlib.import_module("perf_check.external_checks")
        with patch.object(external_checks, "subprocess", boundary):
            return run_python_cli(CHECK_SCRIPT, target, env={**os.environ, "HOME": str(home)})


def section_lines(report, heading_pattern, line_pattern=r"^- "):
    """The lines matching `line_pattern` under the report
    heading matching `heading_pattern`, up to the next `## `
    heading."""
    matched = []
    is_inside = False
    for line in report.splitlines():
        if re.search(heading_pattern, line):
            is_inside = True
            continue
        if line.startswith("## "):
            is_inside = False
        if is_inside and re.search(line_pattern, line):
            matched.append(line)
    return matched


def table_row(report, label_prefix):
    """The first report line holding `| <label_prefix>`, or ""
    when none does."""
    rows = [line for line in report.splitlines() if f"| {label_prefix}" in line]
    return rows[0] if rows else ""


def row_cell(row, index):
    """The `|`-separated cell at `index` (cell 1 is the label),
    stripped, or "" when the row is missing or too short."""
    cells = row.split("|")
    return cells[index].strip() if index < len(cells) else ""


def strip_fixture_prefix(lines, fixture):
    """Each line with its first `<fixture>/` prefix removed."""
    prefix = f"{fixture}/"
    return [line.replace(prefix, "", 1) for line in lines]
