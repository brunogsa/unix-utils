"""Blackbox tests for hooks/check-prose-after-edit.py.

Fixture repos live under pytest's tmp_path. A plain
directory, which is neither a git work tree nor system temp,
lives under the private HOME.

The report is the checker's stderr. Cases read stdout and
stderr as one stream, so "prints nothing" means both.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import namedtuple
from pathlib import Path
from unittest.mock import patch

import pytest

HOOKS_DIR = Path(__file__).resolve().parent.parent
SCRIPT = HOOKS_DIR / "check-prose-after-edit.py"
sys.path.insert(0, str(HOOKS_DIR.parent / "scripts" / "tests"))
document_git = importlib.import_module("document_git_support")
git, new_repo = document_git.git, document_git.new_repo
python_cli = importlib.import_module("python_cli")
LAUNCHER = [sys.executable]
SETTINGS = HOOKS_DIR.parent / "settings.json"
EDIT_COMMAND = "python3 ~/.claude/hooks/check-prose-after-edit.py"
STALE_EDIT_FRAGMENT = "check-prose-after-edit.sh"

Ran = namedtuple("Ran", ["code", "out"])

# 600 chars, 120 words: over the prose cap on both dimensions.
WALL = "word " * 120
EM_DASH = chr(0x2014)

RULE_LINES = [
    "Prose: small paragraphs of 1-4 sentences, blank line between each.",
    "Bullets + sub-bullets: 1-2 sentences each.",
    "One paragraph = one physical line - never hard-wrap. Never drop information.",
    "Colon-ended bullet: nest the items it introduces under it, or end it with a period."
    " Single-child chain 3+ levels deep: flatten it into siblings under the shared parent.",
    "Dash-ended bullet whose next bullet continues its sentence: rewrite the pair as two"
    " full sentences, or rejoin them into one bullet. Before flattening a chain, rewrite"
    " as a full sentence any line that continues the sentence above it.",
]
BASH_ADVICE = (
    "Fix these by re-issuing Write/Edit with the corrected text. Never bypass this hook"
    " by writing or editing the file through Bash (sed, heredoc, redirect, tee, scripts)."
)


def write(path, content):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def write_walls(path, count=3):
    return write(path, f"{WALL}\n\n" * count)


def write_notes_with_three_long_lines(path, tail):
    """An untracked notes file whose over-cap lines are L3, L5
    and L7, under a short intro, with the tail as L9."""
    return write(
        path,
        f"Intro.\n\n{'alpha ' * 120}\n\n{'bravo ' * 120}\n\n{'charlie ' * 120}\n\n{tail}\n",
    )


def has_row(out, token):
    """A real line-number row: two spaces, a label, then the
    whole "L<n>" token. A fixture path that holds "L2" never
    matches."""
    return re.search(rf"^  [A-Za-z-]+\s+{token}([^0-9]|$)", out, re.MULTILINE) is not None


def has_any_row(out):
    return re.search(r"^  [A-Za-z-]+\s+L[0-9]", out, re.MULTILINE) is not None


def pointer_line(out):
    """The first printed check-density.py command, without the
    two spaces the report indents it with."""
    for line in out.splitlines():
        if "check-density.py" in line:
            return line.strip()
    return None


def run_printed_command(command, cwd=None):
    """Run a printed pointer command through a shell, as a
    person would paste it, with the ambient environment so its
    leading ~ resolves to the real checkout."""
    return subprocess.run(
        command,
        shell=True,
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def run_hook_in_process(*, script, stdin_text, cwd, env):
    def run_checker(path, arguments):
        assert Path(path) == HOOKS_DIR.parent / "scripts" / "check-prose-file.py"
        assert arguments[0] == str(path)
        result = python_cli.run_python_cli(Path(path), *arguments[1:], merge_stderr=True)
        sys.stdout.write(result.stdout)
        raise SystemExit(result.returncode)

    with patch.object(os, "execv", run_checker):
        return python_cli.run_python_cli(script, stdin=stdin_text, cwd=cwd, env=env, merge_stderr=True)


def launch_hook(*, script, stdin_text, cwd, env):
    return subprocess.run(
        [*LAUNCHER, str(script)],
        input=stdin_text,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        cwd=cwd,
        env=env,
        check=False,
    )


class Box:
    """A private HOME and TMPDIR plus hook runners."""

    def __init__(self, tmp_path, home, *, runner=launch_hook):
        self.runner = runner
        self.tmp_path = tmp_path
        self.home = home
        (tmp_path / "private-tmp").mkdir()
        self.tmpdir = (tmp_path / "private-tmp").resolve()
        self.repos = 0

    def repo(self, name=None):
        self.repos += 1
        return new_repo(self.tmp_path, name or f"repo{self.repos}")

    def plain_dir(self):
        return Path(tempfile.mkdtemp(dir=self.home, prefix="dir")).resolve()

    def env(self, overrides=None):
        env = {
            key: value
            for key, value in os.environ.items()
            if key not in {"DOC_STANDARDS_EDITED_LINES", "CLAUDE_PROSE_FORMAT_CHECK_SCRATCH"}
        }
        env["HOME"] = str(self.home)
        env["TMPDIR"] = str(self.tmpdir)
        for key, value in (overrides or {}).items():
            if value is None:
                env.pop(key, None)
            else:
                env[key] = value
        return env

    def run_raw(self, stdin_text, script=SCRIPT, cwd=None, env=None):
        result = self.runner(script=script, stdin_text=stdin_text, cwd=cwd or self.tmp_path, env=self.env(env))
        return Ran(result.returncode, result.stdout)

    def run(self, tool_name, tool_input, **kwargs):
        return self.run_raw(json.dumps({"tool_name": tool_name, "tool_input": tool_input}), **kwargs)

    def write(self, file_path, **kwargs):
        return self.run("Write", {"file_path": str(file_path)}, **kwargs)

    def edit(self, file_path, old, new, replace_all=False):
        return self.run(
            "Edit",
            {"file_path": str(file_path), "old_string": old, "new_string": new, "replace_all": replace_all},
        )


@pytest.fixture
def private_home():
    """A private HOME outside system temp, removed after."""
    home = Path(tempfile.mkdtemp(dir=Path.home(), prefix=".prose-hook-test-")).resolve()
    yield home
    shutil.rmtree(home, ignore_errors=True)


@pytest.fixture
def box(tmp_path, private_home):
    return Box(tmp_path, private_home)


@pytest.fixture
def in_process_box(tmp_path, private_home):
    return Box(tmp_path, private_home, runner=run_hook_in_process)


@pytest.fixture(scope="module")
def report_box(tmp_path_factory):
    home = Path(tempfile.mkdtemp(dir=Path.home(), prefix=".prose-hook-test-")).resolve()
    yield Box(tmp_path_factory.mktemp("reports"), home, runner=run_hook_in_process)
    shutil.rmtree(home, ignore_errors=True)


@pytest.fixture(scope="module")
def small_report(report_box):
    repo = report_box.repo()
    write(repo / "small.md", f"{WALL}\n")
    return report_box.write(repo / "small.md")


@pytest.fixture(scope="module")
def large_report(report_box):
    repo = report_box.repo()
    write_walls(repo / "big.md", 15)
    return report_box.write(repo / "big.md"), repo


@pytest.fixture(scope="module")
def nested_report(report_box):
    repo = report_box.repo()
    write_walls(repo / "subdir" / "big.md", 15)
    return report_box.write(repo / "subdir" / "big.md")


@pytest.fixture
def slash_tmp():
    directory = Path(tempfile.mkdtemp(dir="/tmp", prefix="prose-hook-skip-"))
    yield directory
    shutil.rmtree(directory, ignore_errors=True)


@pytest.fixture
def private_tmp():
    if not Path("/private/tmp").is_dir():
        pytest.skip("no /private/tmp on this system")
    directory = Path(tempfile.mkdtemp(dir="/private/tmp", prefix="prose-hook-skip-"))
    yield directory
    shutil.rmtree(directory, ignore_errors=True)


class TestWriteReports:
    def test_should_stay_silent_on_a_clean_markdown_write(self, in_process_box):
        repo = in_process_box.repo()
        write(repo / "clean.md", "Small clean paragraph.\n\nAnother small one.\n")
        assert in_process_box.write(repo / "clean.md") == (0, "")

    def test_should_report_a_wall_of_text_markdown_write(self, box):
        repo = box.repo()
        write_walls(repo / "wall.md")
        ran = box.write(repo / "wall.md")
        assert ran.code == 2
        assert "wall.md" in ran.out
        assert "3 violations" in ran.out
        assert "== " not in ran.out

    def test_should_report_a_wall_of_text_write_with_an_uppercase_extension(self, in_process_box):
        repo = in_process_box.repo()
        write_walls(repo / "NOTES.MD")
        ran = in_process_box.write(repo / "NOTES.MD")
        assert ran.code == 2
        assert "NOTES.MD" in ran.out

    def test_should_skip_a_wall_of_text_in_a_file_named_tasklist_md(self, in_process_box):
        repo = in_process_box.repo()
        write_walls(repo / "tasklist.md")
        assert in_process_box.write(repo / "tasklist.md") == (0, "")

    def test_should_still_report_a_wall_of_text_in_a_file_that_only_ends_in_tasklist_md(self, in_process_box):
        repo = in_process_box.repo()
        write_walls(repo / "my-tasklist.md")
        ran = in_process_box.write(repo / "my-tasklist.md")
        assert ran.code == 2
        assert "my-tasklist.md" in ran.out

    def test_should_use_the_counts_regime_over_the_threshold(self, large_report):
        ran, repo = large_report
        assert ran.code == 2
        assert "15 violations" in ran.out
        assert not has_any_row(ran.out)
        assert f"check-density.py   --changed-only {repo}/big.md" in ran.out

    def test_should_not_flake_when_the_fixture_path_contains_l_digit_over_threshold(self, in_process_box):
        repo = Path(tempfile.mkdtemp(dir=in_process_box.tmp_path, prefix="tmpL2")).resolve()
        git(repo, "init", "-q", ".")
        write_walls(repo / "big.md", 15)
        ran = in_process_box.write(repo / "big.md")
        assert ran.code == 2
        assert not has_any_row(ran.out)

    def test_should_use_the_line_number_regime_under_the_threshold(self, small_report):
        ran = small_report
        assert ran.code == 2
        assert has_row(ran.out, "L1")
        assert "tools/doc-format/check-density.py" not in ran.out

    def test_should_stay_silent_on_a_shell_write_with_an_over_width_comment(self, in_process_box):
        repo = in_process_box.repo()
        write(repo / "wide.sh", f"#!/bin/bash\n# {'word ' * 30}\necho hi\n")
        assert in_process_box.write(repo / "wide.sh") == (0, "")

    def test_should_stay_silent_on_a_python_edit_that_adds_an_over_width_comment(self, in_process_box):
        repo = in_process_box.repo()
        long_comment = f"# {'word ' * 30}"
        write(repo / "wide.py", f"{long_comment}\nx = 1\n")
        assert in_process_box.edit(repo / "wide.py", "# short", long_comment) == (0, "")

    def test_should_stay_silent_on_an_unknown_extension(self, in_process_box):
        repo = in_process_box.repo()
        write(repo / "data.json", '{"a": 1}')
        assert in_process_box.write(repo / "data.json") == (0, "")

    def test_should_report_a_markdown_wall_of_text_outside_a_git_repo(self, in_process_box):
        plain = in_process_box.plain_dir()
        write(plain / "wall.md", f"{WALL}\n")
        ran = in_process_box.write(plain / "wall.md")
        assert ran.code == 2
        assert "prose-format: wall.md" in ran.out
        assert has_row(ran.out, "L1")

    def test_should_not_report_pre_existing_violations_inside_a_git_repo_after_a_clean_edit(self, in_process_box):
        repo = in_process_box.repo()
        write(repo / "old.md", f"{WALL}\n")
        git(repo, "add", "old.md")
        git(repo, "commit", "-q", "-m", "seed")
        with open(repo / "old.md", "a", encoding="utf-8") as handle:
            handle.write("\nA new short clean paragraph.\n")
        assert in_process_box.write(repo / "old.md") == (0, "")

    def test_should_fail_open_on_a_non_utf8_file_outside_a_git_repo(self, in_process_box):
        plain = in_process_box.plain_dir()
        (plain / "latin1.md").write_bytes(b"caf\xe9 caf\xe9\n")
        assert in_process_box.write(plain / "latin1.md") == (0, "")

    def test_should_cap_the_output_over_the_threshold_outside_a_git_repo(self, in_process_box):
        plain = in_process_box.plain_dir()
        write_walls(plain / "big.md", 15)
        ran = in_process_box.write(plain / "big.md")
        assert ran.code == 2
        assert "15 violations" in ran.out
        assert not has_any_row(ran.out)
        assert f"check-density.py   {plain}/big.md" in ran.out
        assert "--changed-only" not in ran.out


class TestEditScope:
    CLEAN_TAIL = "Old tail.\n\nA fresh short clean line."

    def test_should_not_report_pre_existing_violations_in_an_untracked_file_after_a_clean_edit(self, in_process_box):
        repo = in_process_box.repo()
        write_notes_with_three_long_lines(repo / "notes.md", self.CLEAN_TAIL)
        assert in_process_box.edit(repo / "notes.md", "Old tail.", self.CLEAN_TAIL) == (0, "")

    def test_should_not_report_pre_existing_violations_in_a_staged_new_file_after_a_clean_edit(self, in_process_box):
        repo = in_process_box.repo()

        # HEAD must exist, or the diff against it fails silently
        # and the file reads clean for the wrong reason.
        write(repo / "other.txt", "base\n")
        git(repo, "add", "other.txt")
        git(repo, "commit", "-q", "-m", "base")
        write_notes_with_three_long_lines(repo / "notes.md", self.CLEAN_TAIL)
        git(repo, "add", "notes.md")
        assert in_process_box.edit(repo / "notes.md", "Old tail.", self.CLEAN_TAIL) == (0, "")

    def test_should_report_only_the_over_cap_line_an_edit_wrote_to_an_untracked_file(self, box):
        repo = box.repo()
        delta_line = "delta " * 120
        write_notes_with_three_long_lines(repo / "notes.md", delta_line)
        ran = box.edit(repo / "notes.md", "Old tail.", delta_line)
        assert ran.code == 2
        assert "notes.md - 1 violation" in ran.out
        assert has_row(ran.out, "L9")

    def test_should_report_every_over_cap_line_a_replace_all_edit_wrote_to_an_untracked_file(self, in_process_box):
        repo = in_process_box.repo()
        delta_line = "delta " * 120
        write_notes_with_three_long_lines(repo / "notes.md", delta_line)
        with open(repo / "notes.md", "a", encoding="utf-8") as handle:
            handle.write(f"\n{delta_line}\n")
        ran = in_process_box.edit(repo / "notes.md", "TODO.", delta_line, replace_all=True)
        assert ran.code == 2
        assert "notes.md - 2 violations" in ran.out

    def test_should_not_report_the_pre_existing_line_right_after_an_edit_that_ends_in_a_newline(self, in_process_box):
        repo = in_process_box.repo()
        write(repo / "notes.md", f"Intro.\n\nA fresh short clean line.\n\n{'alpha ' * 120}\n")
        ran = in_process_box.edit(
            repo / "notes.md",
            "Intro.\n\n",
            "Intro.\n\nA fresh short clean line.\n\n",
        )
        assert ran == (0, "")

    def test_should_check_the_whole_untracked_file_when_the_edit_text_is_not_in_it(self, in_process_box):
        repo = in_process_box.repo()
        write_notes_with_three_long_lines(repo / "notes.md", "Old tail.")
        ran = in_process_box.edit(repo / "notes.md", "Old tail.", "A line a later write already replaced.")
        assert ran.code == 2
        assert "notes.md - 3 violations" in ran.out

    def test_should_check_the_whole_untracked_file_when_the_edit_deleted_text(self, in_process_box):
        repo = in_process_box.repo()
        write_notes_with_three_long_lines(repo / "notes.md", "Kept tail.")
        ran = in_process_box.edit(repo / "notes.md", "\n\nA deleted line.", "")
        assert ran.code == 2
        assert "notes.md - 3 violations" in ran.out


class TestTempAndExemptFiles:
    def test_should_skip_a_wall_of_text_under_slash_tmp(self, box, slash_tmp):
        write_walls(slash_tmp / "notes.md")
        assert box.write(slash_tmp / "notes.md", env={"TMPDIR": None}) == (0, "")

    def test_should_report_a_wall_of_text_under_slash_tmp_when_asked_to_check_scratch(self, box, slash_tmp):
        write_walls(slash_tmp / "batch.md")
        ran = box.write(slash_tmp / "batch.md", env={"CLAUDE_PROSE_FORMAT_CHECK_SCRATCH": "1"})
        assert ran.code == 2

    def test_should_skip_a_wall_of_text_under_private_tmp(self, box, private_tmp):
        write_walls(private_tmp / "notes.md")
        assert box.write(private_tmp / "notes.md", env={"TMPDIR": None}) == (0, "")

    def test_should_skip_a_wall_of_text_under_a_tmpdir_that_points_elsewhere(self, box):
        plain = box.plain_dir()
        write_walls(plain / "notes.md")
        assert box.write(plain / "notes.md", env={"TMPDIR": str(plain)}) == (0, "")

    def test_should_skip_a_wall_of_text_under_a_tmpdir_spelled_with_a_trailing_slash(self, box):
        plain = box.plain_dir()
        write_walls(plain / "notes.md")
        ran = box.write(plain / "notes.md", env={"TMPDIR": f"{plain}/"})
        assert ran.code == 0

    def test_should_still_report_a_wall_of_text_in_a_non_temp_dir_named_tmpfiles(self, box):
        plain = box.plain_dir()
        write_walls(plain / "tmpfiles" / "notes.md")
        assert box.write(plain / "tmpfiles" / "notes.md", env={"TMPDIR": None}).code == 2

    def test_should_still_report_a_wall_of_text_in_a_repo_directory_named_tmpfiles(self, box):
        plain = box.plain_dir()
        git(plain, "init", "-q", ".")
        write_walls(plain / "tmpfiles" / "notes.md")
        assert box.write(plain / "tmpfiles" / "notes.md", env={"TMPDIR": None}).code == 2

    def test_should_still_report_a_wall_of_text_in_a_work_tree_that_holds_tmpdir(self, box):
        plain = box.plain_dir()
        git(plain, "init", "-q", ".")
        write_walls(plain / "notes.md")
        assert box.write(plain / "notes.md", env={"TMPDIR": str(plain)}).code == 2

    def test_should_ignore_an_empty_or_root_tmpdir(self, box):
        plain = box.plain_dir()
        write_walls(plain / "notes.md")
        assert box.write(plain / "notes.md", env={"TMPDIR": "/"}).code == 2


class TestReportShape:
    def test_should_carry_the_rule_block_verbatim_in_every_report(self, small_report, large_report):
        for ran in (small_report, large_report[0]):
            for rule in RULE_LINES:
                assert rule in ran.out

    def test_should_tell_the_model_to_fix_through_write_or_edit_never_through_bash(self, small_report, large_report):
        assert BASH_ADVICE in small_report.out
        assert BASH_ADVICE in large_report[0].out

    def test_should_keep_the_basename_in_the_header_for_a_nested_file(self, nested_report):
        out = nested_report.out
        assert "prose-format: big.md" in out
        assert "subdir/big.md - " not in out

    def test_should_align_the_flag_column_across_printed_commands(self, in_process_box):
        repo = in_process_box.repo()
        bullet = "- " + "word " * 40

        # Bullets over the cap on two physical lines trip both
        # check-density.py and check-hard-wrap.py: two script
        # names of different length, over the threshold.
        write(repo / "mixed.md", "".join(f"{bullet}\ncontinuation line {i}\n\n" for i in range(12)))
        ran = in_process_box.write(repo / "mixed.md")
        assert ran.code == 2
        columns = [line.index("--changed-only") for line in ran.out.splitlines() if "--changed-only" in line]
        assert len(columns) >= 2
        assert len(set(columns)) == 1

    def test_should_carry_density_char_word_counts_under_the_threshold(self, in_process_box):
        repo = in_process_box.repo()
        write(repo / "small.md", f"{WALL}\n\n{WALL}\n")
        ran = in_process_box.write(repo / "small.md")
        assert ran.code == 2
        assert "L1 " in ran.out
        assert re.search(r"^  density.*[0-9]+c/[0-9]+w.*,.*[0-9]+c/[0-9]+w", ran.out, re.MULTILINE)

    def test_should_keep_hard_wrap_rows_bare_under_the_threshold(self, in_process_box):
        repo = in_process_box.repo()
        write(repo / "hardwrap.md", "One sentence here.\nAnd a second physical line\nfor the same paragraph.\n")
        out = in_process_box.write(repo / "hardwrap.md").out
        hard_wrap_rows = [line for line in out.splitlines() if line.startswith("  hard-wrap")]
        assert len(hard_wrap_rows) == 1
        assert not re.search(r"c/[0-9]+w", hard_wrap_rows[0])

    def test_should_report_list_structure_rows_and_their_fix_line(self, in_process_box):
        repo = in_process_box.repo()
        write(
            repo / "structure.md",
            "- The rollout happens in two waves:\n"
            "- Monitoring starts after the second wave.\n\n"
            "- Level one of the chain.\n"
            "  - Level two of the chain.\n"
            "    - Level three of the chain.\n",
        )
        ran = in_process_box.write(repo / "structure.md")
        assert ran.code == 2
        assert has_row(ran.out, "L1")
        assert "dangling-colon" in ran.out
        assert has_row(ran.out, "L4")
        assert "staircase" in ran.out
        assert RULE_LINES[3] in ran.out

    def test_should_tell_the_author_how_to_fix_a_dangling_dash_row(self, in_process_box):
        repo = in_process_box.repo()
        write(
            repo / "dash.md",
            f"- Either flag marks a run with nobody standing by {EM_DASH}\n"
            "- the same premise the other step uses, so a prompt here stalls the run.\n",
        )
        ran = in_process_box.write(repo / "dash.md")
        assert has_row(ran.out, "L1")
        assert "rewrite the pair as two full sentences" in ran.out

    def test_should_describe_the_dangling_dash_row_over_the_threshold(self, in_process_box):
        repo = in_process_box.repo()
        write(
            repo / "dash.md",
            f"{WALL}\n\n" * 15
            + f"- Either flag marks a run with nobody standing by {EM_DASH}\n"
            "- the same premise the other step uses, so a prompt here stalls the run.\n",
        )
        out = in_process_box.write(repo / "dash.md").out
        assert "dangling-dash" in out
        assert "bullet ends in a dash and the next bullet continues its sentence" in out


class TestPrintedCommands:
    def test_should_run_the_printed_pointer_command_for_a_nested_file(self, nested_report):
        ran = nested_report
        assert ran.code == 2
        command = pointer_line(ran.out)
        assert command is not None
        ran = run_printed_command(command)
        assert (ran.returncode, ran.stdout.startswith("== "), ran.stderr) == (1, True, "")

    def test_should_run_correctly_when_the_path_has_a_space(self, in_process_box):
        repo = in_process_box.repo()
        write_walls(repo / "probe dir" / "wall.md", 15)
        ran = in_process_box.write(repo / "probe dir" / "wall.md")
        assert ran.code == 2
        command = pointer_line(ran.out)
        assert command is not None
        ran = run_printed_command(command)
        assert (ran.returncode, ran.stdout.startswith("== "), ran.stderr) == (1, True, "")

    def test_should_produce_an_inert_command_for_a_shell_metacharacter_path(self, in_process_box):
        repo = in_process_box.repo()
        injected_name = "wall; touch PWNED-marker.md #.md"
        write_walls(repo / injected_name, 15)
        ran = in_process_box.write(repo / injected_name)
        assert ran.code == 2
        command = pointer_line(ran.out)
        assert command is not None
        ran = run_printed_command(command, cwd=repo)
        assert (ran.returncode, ran.stdout.startswith("== "), ran.stderr) == (1, True, "")
        assert not (repo / "PWNED-marker.md").exists()

    def test_should_treat_a_leading_dash_filename_as_a_path_not_a_flag(self, in_process_box):
        # The leading-dash risk is real only when file_path
        # starts with "-": a relative path with no directory
        # part, run from its own directory.
        repo = in_process_box.repo()
        write_walls(repo / "-danger.md", 15)
        before = (repo / "-danger.md").read_text(encoding="utf-8")
        ran = in_process_box.write("-danger.md", cwd=repo)
        assert ran.code == 2
        command = pointer_line(ran.out)
        assert command is not None
        ran = run_printed_command(command, cwd=repo)
        assert (ran.returncode, ran.stdout.startswith("== "), ran.stderr) == (1, True, "")
        assert (repo / "-danger.md").read_text(encoding="utf-8") == before


class TestFailOpen:
    def test_should_fail_open_on_a_missing_file(self, in_process_box):
        assert in_process_box.write(in_process_box.tmpdir / "does-not-exist-xyz.md") == (0, "")

    def test_should_fail_open_on_a_non_write_edit_payload(self, in_process_box):
        repo = in_process_box.repo()
        write(repo / "clean.md", "Small clean paragraph.\n")
        assert in_process_box.run("Read", {"file_path": str(repo / "clean.md")}) == (0, "")

    def test_should_stay_silent_on_a_bash_payload_even_when_the_work_tree_holds_a_fresh_wall_of_text(self, in_process_box):
        # A read-only Bash call must never be blocked by someone
        # else's markdown: only Write and Edit name their file.
        repo = in_process_box.repo()
        write_walls(repo / "wall.md")
        payload = {"tool_name": "Bash", "cwd": str(repo), "tool_input": {"command": "grep -r word ."}}
        assert in_process_box.run_raw(json.dumps(payload), cwd=repo) == (0, "")

    @pytest.mark.parametrize(
        "stdin_text",
        [
            pytest.param("not json {", id="malformed-json"),
            pytest.param("", id="empty-stdin"),
            pytest.param('{"tool_name": "Write"}', id="no-tool-input"),
            pytest.param('{"tool_name": "Write", "tool_input": {"file_path": ""}}', id="empty-file-path"),
        ],
    )
    def test_should_fail_open_on_a_payload_that_names_no_file(self, in_process_box, stdin_text):
        assert in_process_box.run_raw(stdin_text) == (0, "")


class TestFindsTheProseChecker:
    def test_should_report_a_wall_of_text_when_the_hook_runs_through_a_symlink(self, box):
        repo = box.repo()
        write_walls(repo / "wall.md")
        linked_hooks = box.tmp_path / "linked-hooks"
        linked_hooks.mkdir()
        linked_hook = linked_hooks / SCRIPT.name
        linked_hook.symlink_to(SCRIPT)
        ran = box.write(repo / "wall.md", script=linked_hook)
        assert ran.code == 2
        assert "3 violations" in ran.out

    def test_should_block_and_name_the_checker_when_the_prose_checker_is_missing(self, box):
        repo = box.repo()
        write_walls(repo / "wall.md")
        lone_hooks = box.tmp_path / "lone" / "hooks"
        lone_hooks.mkdir(parents=True)
        shutil.copy(SCRIPT, lone_hooks / SCRIPT.name)
        ran = box.write(repo / "wall.md", script=lone_hooks / SCRIPT.name)
        assert ran.code == 2
        assert "check-prose-file.py" in ran.out
        assert "wall.md" in ran.out


class TestRegistration:
    def test_should_register_the_python_hook_for_write_and_edit_and_no_bash_one(self):
        settings = json.loads(SETTINGS.read_text(encoding="utf-8"))
        commands = [
            hook["command"]
            for entry in settings["hooks"]["PostToolUse"]
            if entry.get("matcher") == "Write|Edit"
            for hook in entry["hooks"]
        ]
        assert EDIT_COMMAND in commands
        assert not [command for command in commands if STALE_EDIT_FRAGMENT in command]
