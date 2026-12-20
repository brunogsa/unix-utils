"""Blackbox CLI tests for check-prose-file.py.

Each case asserts one thing the command prints or exits
with, so a failure names the half that broke. Fixtures live
under pytest's tmp_path, under a throwaway directory in the
home directory (a place that is neither a git work tree nor
system temp), or under /tmp.

The report is the command's stderr and its stdout stays
empty, so cases check stderr whenever they check a report.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import importlib.util
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "check-prose-file.py"
sys.path.insert(0, str(SCRIPT.parent / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
write_shell_stub = importlib.import_module("shell_stub").write_shell_stub
document_git = importlib.import_module("document_git_support")
git, new_repo = document_git.git, document_git.new_repo
LAUNCHER = [sys.executable]

DOC_FORMAT_DIR = "~/unix-utils/configs/ai-docs/agents-cli/tools/doc-format"

USAGE_TAIL = "--worktree|--candidate FILE [edited-line-numbers]\n"

# 600 chars, 120 words: over the prose cap on both dimensions.
WALL = "word " * 120

RULES = (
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

EM_DASH = chr(0x2014)

TWO_LINE_PARAGRAPH = "Line one of it\nline two of it.\n\n"
COLON_BULLETS = "- Intro:\n\n- Other.\n\n"
GAPLESS_BULLETS = "- First.\n  - Detail.\n- Second.\n\n"
STAIRCASE_BULLETS = "- A.\n\n  - B.\n\n    - C.\n\n      - D.\n\nPlain.\n\n"
DASH_BULLETS = f"- Run by {EM_DASH}\n- the premise.\n\n"

# One violation of each label the report can carry.
ONE_EACH = (
    f"{WALL}\n\n"
    + TWO_LINE_PARAGRAPH
    + COLON_BULLETS
    + GAPLESS_BULLETS
    + "- A.\n\n  - B.\n\n    - C.\n\n      - D.\n\n"
    + f"- Run by {EM_DASH}\n- the premise.\n"
)


def run_prose(*args, cwd=None, env_set=None, env_drop=(), script=SCRIPT):
    env = {key: os.environ[key] for key in ("PATH", "HOME", "TMPDIR") if key in os.environ and key not in env_drop}
    env["LANG"] = "C.UTF-8"
    env.update(env_set or {})
    if script == SCRIPT and not (env_set or env_drop):
        return run_python_cli(script, *args, env=env, cwd=cwd)
    return subprocess.run(
        [*LAUNCHER, str(script), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
    )


def commit_all(repo, *names):
    git(repo, "add", *names)
    git(repo, "commit", "-q", "-m", "base")


def write(directory, name, content):
    path = Path(directory) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def header_of(result):
    return result.stderr.splitlines()[0]


def report_rows(result):
    """The label rows between the header and the rules: every
    stderr line that starts with two spaces."""
    return [line for line in result.stderr.splitlines() if line.startswith("  ")]


def checker_lines(result):
    """The printed pointer commands of the counts report."""
    return [line for line in report_rows(result) if line.startswith(f"  {DOC_FORMAT_DIR}/")]


@pytest.fixture
def outside_temp():
    """A directory that is neither inside a git work tree nor
    under the system temp directory. Removed after the test."""
    directory = Path(tempfile.mkdtemp(dir=Path.home(), prefix=".prose-file-test-")).resolve()
    yield directory
    shutil.rmtree(directory, ignore_errors=True)


@pytest.fixture
def slash_tmp():
    directory = Path(tempfile.mkdtemp(dir="/tmp", prefix="prose-file-test-"))
    yield directory
    shutil.rmtree(directory, ignore_errors=True)


class TestArguments:
    BAD_ARGUMENTS = [
        pytest.param([], id="no-arguments"),
        pytest.param(["--candidate"], id="scope-without-file"),
        pytest.param(["--worktree"], id="worktree-without-file"),
        pytest.param(["--worktree", "a.md", "1", "extra"], id="four-arguments"),
        pytest.param(["--changed-only", "a.md"], id="unknown-scope"),
        pytest.param(["candidate", "a.md"], id="scope-without-dashes"),
        pytest.param(["", "a.md"], id="empty-scope"),
        pytest.param(["a.md", "--candidate"], id="scope-after-file"),
    ]

    @pytest.fixture(scope="class", params=BAD_ARGUMENTS)
    @staticmethod
    def bad_argument_result(request):
        return run_prose(*request.param)

    def test_should_exit_2_and_print_nothing_to_stdout_on_bad_arguments(self, bad_argument_result):
        result = bad_argument_result
        assert (result.returncode, result.stdout) == (2, "")

    def test_should_print_the_usage_line_to_stderr_on_bad_arguments(self, bad_argument_result):
        result = bad_argument_result
        assert result.stderr.startswith("Usage: check-prose-file.py ")
        assert result.stderr.endswith(f" {USAGE_TAIL}")
        assert len(result.stderr.splitlines()) == 1

    @pytest.mark.parametrize("flag", ["--help", "-h"])
    def test_should_print_the_usage_to_stdout_and_exit_0_on_request(self, flag):
        result = run_prose(flag)
        assert (result.returncode, result.stderr) == (0, "")
        assert f"check-prose-file.py {USAGE_TAIL}" in result.stdout

    @pytest.mark.parametrize("scope", ["--worktree", "--candidate"])
    def test_should_accept_each_scope_on_a_clean_file(self, tmp_path, scope):
        document = write(tmp_path, "clean.md", "A short line.\n")
        result = run_prose(scope, str(document))
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


class TestFilesThatAreNotChecked:
    def test_should_exit_0_silently_for_a_missing_file(self, tmp_path):
        result = run_prose("--candidate", str(tmp_path / "absent.md"))
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    def test_should_exit_0_silently_for_a_directory_named_like_markdown(self, tmp_path):
        (tmp_path / "folder.md").mkdir()
        result = run_prose("--candidate", str(tmp_path / "folder.md"))
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    @pytest.mark.skipif(os.geteuid() == 0, reason="root reads any file")
    def test_should_exit_0_silently_for_a_file_it_cannot_read(self, tmp_path):
        document = write(tmp_path, "locked.md", WALL + "\n")
        document.chmod(0)
        try:
            result = run_prose("--candidate", str(document))
        finally:
            document.chmod(0o644)
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    @pytest.mark.parametrize("name", ["notes.txt", "notes", "notes.markdown", "notes.md.bak", "notes.json"])
    def test_should_exit_0_silently_for_a_file_that_is_not_markdown(self, tmp_path, name):
        document = write(tmp_path, name, WALL + "\n")
        result = run_prose("--candidate", str(document))
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    def test_should_check_a_file_whose_extension_is_uppercase_md(self, tmp_path):
        document = write(tmp_path, "NOTES.MD", WALL + "\n")
        result = run_prose("--candidate", str(document))
        assert (result.returncode, header_of(result)) == (2, "prose-format: NOTES.MD - 1 violation")

    def test_should_exit_0_silently_for_a_file_named_tasklist_md(self, tmp_path):
        document = write(tmp_path, "tasklist.md", WALL + "\n")
        result = run_prose("--candidate", str(document))
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    def test_should_still_check_a_file_that_only_ends_in_tasklist_md(self, tmp_path):
        document = write(tmp_path, "my-tasklist.md", WALL + "\n")
        result = run_prose("--candidate", str(document))
        assert (result.returncode, header_of(result)) == (2, "prose-format: my-tasklist.md - 1 violation")

    def test_should_exit_0_silently_for_an_empty_file(self, tmp_path):
        document = write(tmp_path, "empty.md", "")
        result = run_prose("--candidate", str(document))
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    def test_should_exit_0_silently_for_a_file_that_is_not_utf8(self, tmp_path):
        document = tmp_path / "latin1.md"
        document.write_bytes("caf\xe9 caf\xe9\n".encode("latin-1"))
        result = run_prose("--candidate", str(document))
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


class TestCleanFile:
    def test_should_exit_0_and_report_nothing_for_a_clean_file(self, tmp_path):
        document = write(tmp_path, "clean.md", "Small clean paragraph.\n\nAnother small one.\n")
        result = run_prose("--candidate", str(document))
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


class TestReportUnderTheThreshold:
    @pytest.fixture(scope="class")
    @staticmethod
    def single_density(tmp_path_factory):
        document = write(tmp_path_factory.mktemp("single-density"), "wall.md", WALL + "\n")
        return run_prose("--candidate", str(document))

    @pytest.fixture(scope="class")
    @staticmethod
    def two_density(tmp_path_factory):
        document = write(tmp_path_factory.mktemp("two-density"), "walls.md", f"{WALL}\n\n{WALL}\n")
        return run_prose("--candidate", str(document))

    @pytest.fixture(scope="class")
    @staticmethod
    def all_labels(tmp_path_factory):
        document = write(tmp_path_factory.mktemp("all-labels"), "mix.md", ONE_EACH)
        return run_prose("--candidate", str(document))

    def test_should_print_the_whole_report_to_stderr_for_one_density_violation(self, single_density):
        result = single_density
        expected = "prose-format: wall.md - 1 violation\n\n  density   L1 600c/120w\n\n" + RULES
        assert result.stderr == expected

    def test_should_leave_stdout_empty_when_it_reports(self, single_density):
        result = single_density
        assert (result.stdout, result.stderr.startswith("prose-format: ")) == ("", True)

    def test_should_exit_2_when_it_reports(self, single_density):
        result = single_density
        assert result.returncode == 2

    def test_should_pluralize_the_header_for_two_violations(self, two_density):
        result = two_density
        assert header_of(result) == "prose-format: walls.md - 2 violations"

    def test_should_show_only_the_basename_in_the_header_for_a_nested_file(self, tmp_path):
        document = write(tmp_path, "subdir/deeper/wall.md", WALL + "\n")
        result = run_prose("--candidate", str(document))
        assert header_of(result) == "prose-format: wall.md - 1 violation"

    def test_should_carry_chars_and_words_for_each_density_line(self, two_density):
        result = two_density
        assert report_rows(result) == ["  density   L1 600c/120w, L3 600c/120w"]

    def test_should_keep_hard_wrap_rows_bare_line_numbers(self, tmp_path):
        document = write(tmp_path, "wrapped.md", "One sentence here.\nAnd a second physical line\nfor the same paragraph.\n")
        result = run_prose("--candidate", str(document))
        assert report_rows(result) == ["  hard-wrap   L2, L3"]

    def test_should_report_a_bullet_missing_its_blank_line(self, tmp_path):
        document = write(tmp_path, "gap.md", "- First.\n  - Detail.\n- Second.\n")
        result = run_prose("--candidate", str(document))
        assert report_rows(result) == ["  bullet-gap   L2"]

    def test_should_report_a_bullet_ending_in_a_colon_with_no_deeper_item(self, tmp_path):
        document = write(tmp_path, "colon.md", "- Intro:\n\n- Other.\n")
        result = run_prose("--candidate", str(document))
        assert report_rows(result) == ["  dangling-colon   L1"]

    def test_should_report_three_single_child_bullets_each_a_level_deeper(self, tmp_path):
        document = write(tmp_path, "stairs.md", "- A.\n\n  - B.\n\n    - C.\n\n      - D.\n")
        result = run_prose("--candidate", str(document))
        assert report_rows(result) == ["  staircase   L1"]

    def test_should_report_a_bullet_ending_in_a_dash_that_the_next_bullet_continues(self, tmp_path):
        document = write(tmp_path, "dash.md", f"- Either flag marks a run {EM_DASH}\n- the same premise.\n")
        result = run_prose("--candidate", str(document))
        assert report_rows(result) == ["  dangling-dash   L1"]

    def test_should_list_each_label_once_in_checker_order_with_aligned_rows(self, all_labels):
        result = all_labels
        assert report_rows(result) == [
            "  density          L1 600c/120w",
            "  hard-wrap        L4",
            "  bullet-gap       L11",
            "  dangling-colon   L6",
            "  staircase        L14",
            "  dangling-dash    L22",
        ]

    def test_should_report_each_row_even_when_a_checker_of_another_label_also_hits(self, all_labels):
        result = all_labels
        assert header_of(result) == "prose-format: mix.md - 6 violations"

    def test_should_not_print_pointer_commands_under_the_threshold(self, all_labels):
        result = all_labels
        assert (len(report_rows(result)), checker_lines(result)) == (6, [])

    def test_should_stay_under_the_threshold_at_exactly_10_violations(self, tmp_path):
        document = write(tmp_path, "ten.md", "\n\n".join([WALL] * 10) + "\n")
        result = run_prose("--candidate", str(document))
        assert "  density   " + ", ".join(f"L{n} 600c/120w" for n in range(1, 20, 2)) in result.stderr


class TestReportOverTheThreshold:
    @pytest.fixture(scope="class")
    @staticmethod
    def counts(tmp_path_factory):
        document = write(tmp_path_factory.mktemp("counts"), "big.md", "\n\n".join([WALL] * 11) + "\n")
        return run_prose("--candidate", str(document)), document

    @pytest.fixture(scope="class")
    @staticmethod
    def mixed_counts(tmp_path_factory):
        document = write(
            tmp_path_factory.mktemp("mixed-counts"),
            "mixed.md",
            "\n\n".join([WALL] * 12) + f"\n\n- Run by {EM_DASH}\n- the premise.\n",
        )
        return run_prose("--candidate", str(document)), document

    def test_should_switch_to_per_label_counts_at_11_violations(self, counts):
        result, _ = counts
        assert header_of(result) == "prose-format: big.md - 11 violations"
        assert report_rows(result)[0] == "  density    11  line over its cap (prose 512c/64w, bullet 256c/32w)"

    def test_should_print_no_line_number_rows_over_the_threshold(self, counts):
        result, _ = counts
        rows = report_rows(result)
        numbered_rows = [row for row in rows if re.match(r"  [a-z-]+\s+L\d", row)]
        assert (len(rows), numbered_rows) == (2, [])

    def test_should_print_the_whole_counts_report_to_stderr(self, counts):
        result, document = counts
        expected = (
            "prose-format: big.md - 11 violations\n\n"
            "  density    11  line over its cap (prose 512c/64w, bullet 256c/32w)\n\n"
            + RULES
            + f"\n  {DOC_FORMAT_DIR}/check-density.py   {shlex.quote(str(document))}\n"
        )
        assert result.stderr == expected

    def test_should_exit_2_with_empty_stdout_over_the_threshold(self, counts):
        result, _ = counts
        assert (result.returncode, result.stdout) == (2, "")

    @pytest.mark.parametrize(
        "block, row",
        [
            pytest.param(
                TWO_LINE_PARAGRAPH,
                "  hard-wrap    11  paragraph split across physical lines",
                id="hard-wrap",
            ),
            pytest.param(
                GAPLESS_BULLETS,
                "  bullet-gap    11  bullet missing its blank line",
                id="bullet-gap",
            ),
            pytest.param(
                COLON_BULLETS,
                "  dangling-colon    11  bullet ends in a colon but introduces no deeper item",
                id="dangling-colon",
            ),
            pytest.param(
                DASH_BULLETS,
                "  dangling-dash    11  bullet ends in a dash and the next bullet continues its sentence",
                id="dangling-dash",
            ),
            pytest.param(
                STAIRCASE_BULLETS,
                "  staircase    11  3+ single-child bullets, each a level deeper",
                id="staircase",
            ),
        ],
    )
    def test_should_describe_each_label_with_its_count(self, tmp_path, block, row):
        document = write(tmp_path, "kind.md", block * 11)
        result = run_prose("--candidate", str(document))
        assert report_rows(result)[0] == row

    def test_should_pad_every_label_to_the_widest_label_of_the_report(self, mixed_counts):
        result, _ = mixed_counts
        assert report_rows(result)[:2] == [
            "  density          12  line over its cap (prose 512c/64w, bullet 256c/32w)",
            "  dangling-dash     1  bullet ends in a dash and the next bullet continues its sentence",
        ]

    def test_should_print_one_pointer_command_for_each_checker_that_hit_in_checker_order(self, mixed_counts):
        result, document = mixed_counts
        quoted = shlex.quote(str(document))
        assert checker_lines(result) == [
            f"  {DOC_FORMAT_DIR}/check-density.py            {quoted}",
            f"  {DOC_FORMAT_DIR}/check-bullet-structure.py   {quoted}",
        ]

    def test_should_not_print_a_pointer_command_for_a_checker_that_stayed_clean(self, counts):
        result, _ = counts
        assert [line.split()[0].rsplit("/", 1)[-1] for line in checker_lines(result)] == ["check-density.py"]

    def test_should_name_the_scope_flag_in_each_pointer_command_for_a_work_tree_file(self, tmp_path):
        repo = new_repo(tmp_path)
        document = write(repo, "big.md", "\n\n".join([WALL] * 11) + "\n")
        result = run_prose("--worktree", str(document))
        assert checker_lines(result) == [
            f"  {DOC_FORMAT_DIR}/check-density.py   --changed-only {shlex.quote(str(document))}"
        ]

    def test_should_put_the_end_of_options_marker_before_a_leading_dash_file_name(self, tmp_path):
        repo = new_repo(tmp_path)
        write(repo, "-danger.md", "\n\n".join([WALL] * 11) + "\n")
        result = run_prose("--worktree", "-danger.md", cwd=repo)
        assert checker_lines(result) == [
            f"  {DOC_FORMAT_DIR}/check-density.py   --changed-only -- -danger.md"
        ]

    def test_should_print_a_pointer_command_that_splits_back_into_the_path_for_a_spaced_path(self, tmp_path):
        repo = new_repo(tmp_path)
        document = write(repo, "probe dir/big wall.md", "\n\n".join([WALL] * 11) + "\n")
        result = run_prose("--worktree", str(document))
        arguments = shlex.split(checker_lines(result)[0])
        assert arguments[1:] == ["--changed-only", str(document)]

    def test_should_print_an_inert_pointer_command_for_a_path_with_shell_metacharacters(self, tmp_path):
        repo = new_repo(tmp_path)
        document = write(repo, "wall; touch PWNED-marker.md #.md", "\n\n".join([WALL] * 11) + "\n")
        result = run_prose("--worktree", str(document))
        arguments = shlex.split(checker_lines(result)[0])
        assert arguments[1:] == ["--changed-only", str(document)]


class TestScope:
    def test_should_check_the_whole_file_under_candidate_even_in_a_work_tree(self, tmp_path):
        repo = new_repo(tmp_path)
        write(repo, "notes.md", WALL + "\n")
        commit_all(repo, "notes.md")
        result = run_prose("--candidate", str(repo / "notes.md"))
        assert report_rows(result) == ["  density   L1 600c/120w"]

    def test_should_ignore_a_violation_committed_in_a_work_tree_under_worktree(self, tmp_path):
        repo = new_repo(tmp_path)
        write(repo, "notes.md", WALL + "\n")
        commit_all(repo, "notes.md")
        result = run_prose("--worktree", str(repo / "notes.md"))
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    def test_should_report_only_the_line_added_since_the_commit_under_worktree(self, tmp_path):
        repo = new_repo(tmp_path)
        write(repo, "notes.md", WALL + "\n")
        commit_all(repo, "notes.md")
        write(repo, "notes.md", f"{WALL}\n\n{WALL}\n")
        result = run_prose("--worktree", str(repo / "notes.md"))
        assert report_rows(result) == ["  density   L3 600c/120w"]

    def test_should_check_every_line_of_an_untracked_file_under_worktree(self, tmp_path):
        repo = new_repo(tmp_path)
        document = write(repo, "fresh.md", f"{WALL}\n\n{WALL}\n")
        result = run_prose("--worktree", str(document))
        assert report_rows(result) == ["  density   L1 600c/120w, L3 600c/120w"]

    def test_should_check_the_whole_file_outside_a_work_tree_under_worktree(self, outside_temp):
        document = write(outside_temp, "wall.md", f"{WALL}\n\n{WALL}\n")
        result = run_prose("--worktree", str(document))
        assert report_rows(result) == ["  density   L1 600c/120w, L3 600c/120w"]

    def test_should_check_the_whole_file_outside_a_work_tree_under_candidate(self, outside_temp):
        document = write(outside_temp, "wall.md", f"{WALL}\n\n{WALL}\n")
        result = run_prose("--candidate", str(document))
        assert report_rows(result) == ["  density   L1 600c/120w, L3 600c/120w"]

    def test_should_decide_the_scope_from_the_files_directory_not_the_invokers_cwd(self, tmp_path, outside_temp):
        repo = new_repo(tmp_path)
        document = write(outside_temp, "wall.md", f"{WALL}\n\n{WALL}\n")
        result = run_prose("--worktree", str(document), cwd=repo)
        assert report_rows(result) == ["  density   L1 600c/120w, L3 600c/120w"]

    def test_should_limit_an_untracked_file_to_the_edited_lines_it_is_given(self, tmp_path):
        repo = new_repo(tmp_path)
        document = write(repo, "fresh.md", f"ok line\n\n{WALL}\n\n{WALL}\n")
        result = run_prose("--worktree", str(document), "3")
        assert report_rows(result) == ["  density   L3 600c/120w"]

    def test_should_accept_several_space_separated_edited_lines(self, tmp_path):
        repo = new_repo(tmp_path)
        document = write(repo, "fresh.md", f"{WALL}\n\n{WALL}\n\n{WALL}\n")
        result = run_prose("--worktree", str(document), "1 5")
        assert report_rows(result) == ["  density   L1 600c/120w, L5 600c/120w"]

    def test_should_exit_0_when_the_given_edited_lines_hold_no_violation(self, tmp_path):
        repo = new_repo(tmp_path)
        document = write(repo, "fresh.md", f"ok line\n\n{WALL}\n")
        result = run_prose("--worktree", str(document), "1")
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    def test_should_check_the_whole_file_when_the_edited_lines_are_not_numbers(self, tmp_path):
        repo = new_repo(tmp_path)
        document = write(repo, "fresh.md", f"{WALL}\n\n{WALL}\n")
        result = run_prose("--worktree", str(document), "x")
        assert report_rows(result) == ["  density   L1 600c/120w, L3 600c/120w"]

    def test_should_check_the_whole_file_when_the_edited_lines_argument_is_empty(self, tmp_path):
        repo = new_repo(tmp_path)
        document = write(repo, "fresh.md", f"{WALL}\n\n{WALL}\n")
        result = run_prose("--worktree", str(document), "")
        assert report_rows(result) == ["  density   L1 600c/120w, L3 600c/120w"]

    def test_should_ignore_an_edited_lines_variable_inherited_from_the_environment(self, tmp_path):
        repo = new_repo(tmp_path)
        document = write(repo, "fresh.md", f"{WALL}\n\n{WALL}\n")
        result = run_prose("--worktree", str(document), env_set={"DOC_STANDARDS_EDITED_LINES": "1"})
        assert report_rows(result) == ["  density   L1 600c/120w, L3 600c/120w"]


class TestScratchFilesUnderTemp:
    """The user's convention puts throwaway scratch under the
    system temp directory, so a file there is skipped unless a
    git work tree holds it, the scope is --candidate, or
    CLAUDE_PROSE_FORMAT_CHECK_SCRATCH=1."""

    def test_should_skip_a_file_under_the_system_temp_directory_outside_a_work_tree(self, tmp_path):
        document = write(tmp_path, "plain/wall.md", WALL + "\n")
        result = run_prose("--worktree", str(document))
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    def test_should_skip_a_file_under_slash_tmp(self, slash_tmp):
        document = write(slash_tmp, "wall.md", WALL + "\n")
        result = run_prose("--worktree", str(document), env_set={"TMPDIR": ""})
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    @pytest.mark.skipif(not Path("/private/tmp").is_dir(), reason="no /private/tmp on this system")
    def test_should_skip_a_file_under_private_tmp(self):
        directory = Path(tempfile.mkdtemp(dir="/private/tmp", prefix="prose-file-test-"))
        try:
            document = write(directory, "wall.md", WALL + "\n")
            result = run_prose("--worktree", str(document), env_set={"TMPDIR": ""})
        finally:
            shutil.rmtree(directory, ignore_errors=True)
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    def test_should_skip_a_file_through_a_symlink_that_points_under_temp(self, slash_tmp, outside_temp):
        write(slash_tmp, "wall.md", WALL + "\n")
        (outside_temp / "link").symlink_to(slash_tmp)
        result = run_prose("--worktree", str(outside_temp / "link" / "wall.md"), env_set={"TMPDIR": ""})
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    def test_should_check_a_file_under_temp_when_a_work_tree_holds_it(self, tmp_path):
        repo = new_repo(tmp_path)
        document = write(repo, "wall.md", WALL + "\n")
        result = run_prose("--worktree", str(document))
        assert (result.returncode, header_of(result)) == (2, "prose-format: wall.md - 1 violation")

    def test_should_check_a_file_under_temp_under_candidate(self, tmp_path):
        document = write(tmp_path, "plain/wall.md", WALL + "\n")
        result = run_prose("--candidate", str(document))
        assert (result.returncode, header_of(result)) == (2, "prose-format: wall.md - 1 violation")

    def test_should_check_a_file_under_temp_when_asked_to_check_scratch(self, slash_tmp):
        document = write(slash_tmp, "wall.md", WALL + "\n")
        result = run_prose("--worktree", str(document), env_set={"CLAUDE_PROSE_FORMAT_CHECK_SCRATCH": "1"})
        assert (result.returncode, header_of(result)) == (2, "prose-format: wall.md - 1 violation")

    @pytest.mark.parametrize("value", ["0", "", "true"])
    def test_should_keep_skipping_scratch_unless_the_variable_is_exactly_1(self, slash_tmp, value):
        document = write(slash_tmp, "wall.md", WALL + "\n")
        result = run_prose("--worktree", str(document), env_set={"CLAUDE_PROSE_FORMAT_CHECK_SCRATCH": value})
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    def test_should_skip_a_file_under_a_tmpdir_that_points_elsewhere(self, outside_temp):
        document = write(outside_temp, "wall.md", WALL + "\n")
        result = run_prose("--worktree", str(document), env_set={"TMPDIR": str(outside_temp)})
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    def test_should_skip_a_file_under_a_tmpdir_spelled_with_a_trailing_slash(self, outside_temp):
        document = write(outside_temp, "wall.md", WALL + "\n")
        result = run_prose("--worktree", str(document), env_set={"TMPDIR": f"{outside_temp}/"})
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    def test_should_skip_a_file_in_a_subdirectory_of_a_tmpdir(self, outside_temp):
        document = write(outside_temp, "deep/er/wall.md", WALL + "\n")
        result = run_prose("--worktree", str(document), env_set={"TMPDIR": str(outside_temp)})
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    @pytest.mark.parametrize("tmpdir", ["/", ""])
    def test_should_ignore_a_root_or_empty_tmpdir_so_it_exempts_nothing(self, outside_temp, tmpdir):
        document = write(outside_temp, "wall.md", WALL + "\n")
        result = run_prose("--worktree", str(document), env_set={"TMPDIR": tmpdir})
        assert (result.returncode, header_of(result)) == (2, "prose-format: wall.md - 1 violation")

    def test_should_ignore_an_unset_tmpdir(self, outside_temp):
        document = write(outside_temp, "wall.md", WALL + "\n")
        result = run_prose("--worktree", str(document), env_drop=("TMPDIR",))
        assert (result.returncode, header_of(result)) == (2, "prose-format: wall.md - 1 violation")

    def test_should_ignore_a_tmpdir_that_does_not_exist(self, outside_temp):
        document = write(outside_temp, "wall.md", WALL + "\n")
        result = run_prose("--worktree", str(document), env_set={"TMPDIR": str(outside_temp / "absent")})
        assert (result.returncode, header_of(result)) == (2, "prose-format: wall.md - 1 violation")

    def test_should_check_a_file_outside_temp_in_a_directory_merely_named_tmpfiles(self, outside_temp):
        document = write(outside_temp, "tmpfiles/wall.md", WALL + "\n")
        result = run_prose("--worktree", str(document), env_set={"TMPDIR": str(outside_temp / "tmp")})
        assert (result.returncode, header_of(result)) == (2, "prose-format: wall.md - 1 violation")

    def test_should_check_a_file_in_a_work_tree_that_holds_the_tmpdir(self, outside_temp):
        subprocess.run(["git", "init", "-q", str(outside_temp)], check=True)
        document = write(outside_temp, "wall.md", WALL + "\n")
        result = run_prose("--worktree", str(document), env_set={"TMPDIR": str(outside_temp)})
        assert (result.returncode, header_of(result)) == (2, "prose-format: wall.md - 1 violation")


class TestInstalledThroughSymlinkedDirectories:
    def test_should_report_dense_prose_when_run_through_a_scripts_link_beside_a_hooks_link_and_no_tools_link(
        self, tmp_path
    ):
        install = tmp_path / "install"
        install.mkdir()
        (install / "scripts").symlink_to(SCRIPT.parent)
        (install / "hooks").symlink_to(SCRIPT.parent.parent / "hooks")
        document = write(tmp_path, "wall.md", WALL + "\n")
        result = run_prose("--candidate", str(document), script=install / "scripts" / SCRIPT.name)
        assert (result.returncode, result.stderr.splitlines()[:1]) == (2, ["prose-format: wall.md - 1 violation"])


def copy_install(tmp_path, keep_extensions_file, checker_mode=None):
    """A copy of the command, its checkers and the shared
    extension list under tmp_path, laid out as installed:
    scripts/, tools/doc-format/ and hooks/lib/ side by side."""
    install = tmp_path / "install"
    source = SCRIPT.parent.parent
    ignore = shutil.ignore_patterns("__pycache__", "tests")
    (install / "scripts").mkdir(parents=True)
    shutil.copy2(SCRIPT, install / "scripts" / SCRIPT.name)
    shutil.copy2(SCRIPT.parent / "parse-fences.py", install / "scripts" / "parse-fences.py")
    shutil.copytree(source / "tools" / "doc-format", install / "tools" / "doc-format", ignore=ignore)
    (install / "hooks" / "lib").mkdir(parents=True)
    if keep_extensions_file:
        shutil.copy2(
            source / "hooks" / "lib" / "prose_format_extensions.py",
            install / "hooks" / "lib" / "prose_format_extensions.py",
        )
    if checker_mode is not None:
        (install / "tools" / "doc-format" / "check-density.py").chmod(checker_mode)
    return install / "scripts" / SCRIPT.name


class TestSilentSkipsInACopiedInstall:
    def test_should_exit_0_and_report_nothing_for_every_markdown_file_when_the_extension_list_is_missing(
        self, tmp_path
    ):
        copied = copy_install(tmp_path, keep_extensions_file=False)
        document = write(tmp_path, "wall.md", WALL + "\n")
        result = run_prose("--candidate", str(document), script=copied)
        assert (result.returncode, result.stdout, result.stderr) == (0, "", "")

    def test_should_report_only_the_hard_wrap_row_when_the_density_checker_has_no_exec_bit(self, tmp_path):
        copied = copy_install(tmp_path, keep_extensions_file=True, checker_mode=0o644)
        document = write(tmp_path, "both.md", WALL + "\n\n" + TWO_LINE_PARAGRAPH)
        result = run_prose("--candidate", str(document), script=copied)
        assert (result.returncode, header_of(result), report_rows(result)) == (
            2,
            "prose-format: both.md - 1 violation",
            ["  hard-wrap   L4"],
        )


class TestCheckerExecution:
    @pytest.fixture
    def prose_checker(self):
        spec = importlib.util.spec_from_file_location("prose_checker", SCRIPT)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_should_determine_changed_lines_once_per_worktree_check(self, tmp_path, monkeypatch, prose_checker, capsys):
        repo = new_repo(tmp_path)
        baseline = "".join(f"Clean paragraph {number}.\n\n" for number in range(1, 16))
        document = write(repo, "notes.md", baseline)
        commit_all(repo, "notes.md")
        git_commands = []
        original_run = subprocess.run

        def spy_run(arguments, *args, **kwargs):
            if arguments[0] == "git":
                git_commands.append(tuple(arguments))
            return original_run(arguments, *args, **kwargs)

        monkeypatch.setattr(subprocess, "run", spy_run)

        scope_queries = []
        for content, expected_rows in (
            (baseline + ONE_EACH, [
                "  density          L31 600c/120w",
                "  hard-wrap        L34",
                "  bullet-gap       L41",
                "  dangling-colon   L36",
                "  staircase        L44",
                "  dangling-dash    L52",
            ]),
            (ONE_EACH + "\n" + baseline, [
                "  density          L1 600c/120w",
                "  hard-wrap        L4",
                "  bullet-gap       L11",
                "  dangling-colon   L6",
                "  staircase        L14",
                "  dangling-dash    L22",
            ]),
        ):
            document.write_text(content, encoding="utf-8")
            git_commands.clear()
            status = prose_checker.main(["--worktree", str(document)])
            result = capsys.readouterr()
            assert (status, result.out, result.err.splitlines()[0]) == (
                2, "", "prose-format: notes.md - 6 violations",
            )
            assert [line for line in result.err.splitlines() if line.startswith("  ")] == expected_rows
            scope_queries.append(tuple(
                sum(option in command for command in git_commands)
                for option in ("--is-inside-work-tree", "--show-toplevel", "-U0")
            ))

        for membership_queries, root_queries, diff_queries in scope_queries:
            assert membership_queries + root_queries >= 1
            assert membership_queries <= 1
            assert root_queries <= 1
            assert diff_queries == 1

    @pytest.mark.parametrize(
        "termination, expected",
        [("", None), ("raise RuntimeError('checker failed')", "7:600:120\n")],
        ids=["normal-return", "exception-after-finding"],
    )
    def test_should_keep_findings_only_on_python_checker_failure(
        self, tmp_path, prose_checker, termination, expected
    ):
        checker = write(
            tmp_path, "checker.py",
            f"#!/usr/bin/env python3\nprint('7:600:120')\n{termination}\n",
        )
        assert prose_checker.run_checker(checker, "", "notes.md", {}) == expected

    def test_should_restore_arguments_and_the_edited_line_scope_after_a_python_checker_crashes(
        self, tmp_path, monkeypatch, prose_checker
    ):
        checker = write(
            tmp_path, "checker.py",
            "#!/usr/bin/env python3\nimport os\nimport sys\n"
            "print(sys.argv[1], os.environ['DOC_STANDARDS_EDITED_LINES'])\n"
            "raise RuntimeError('checker failed')\n",
        )
        monkeypatch.setattr(sys, "argv", ["parent", "--keep"])
        monkeypatch.setenv("DOC_STANDARDS_EDITED_LINES", "19")

        output = prose_checker.run_checker(
            checker, "--changed-only", "notes.md", {"DOC_STANDARDS_EDITED_LINES": "7"}
        )

        assert output == "--changed-only 7\n"
        assert sys.argv == ["parent", "--keep"]
        assert os.environ["DOC_STANDARDS_EDITED_LINES"] == "19"

    @pytest.mark.parametrize("status, expected", [(1, "7:600:120\n"), (2, None)])
    def test_should_accept_shell_checker_output_only_for_findings(
        self, tmp_path, prose_checker, status, expected
    ):
        checker = tmp_path / "checker.sh"
        write_shell_stub(checker, f"#!/bin/sh\nprintf '7:600:120\\n'\nexit {status}\n")

        assert prose_checker.run_checker(checker, "", "notes.md", dict(os.environ)) == expected

    @pytest.mark.parametrize(
        "script",
        [
            pytest.param("#!/usr/bin/env python3\nraise RuntimeError('checker failed')\n", id="python-crash"),
            pytest.param("#!/usr/bin/env python3\nraise SystemExit(2)\n", id="python-exit-2"),
            pytest.param("#!/bin/sh\nexit 0\n", id="shell-success"),
        ],
    )
    def test_should_discard_cached_line_numbers_after_a_python_error_or_shell_check(
        self, tmp_path, prose_checker, script
    ):
        checker = write(tmp_path, "checker", script)
        checker.chmod(0o755)
        changed_line_scope = {"notes.md": {7, 19}}

        prose_checker.run_checker(checker, "--changed-only", "notes.md", dict(os.environ), changed_line_scope)

        assert changed_line_scope == {}

    def test_should_collect_valid_findings_when_other_checkers_are_absent_or_emit_incomplete_rows(
        self, tmp_path, prose_checker
    ):
        for name, output in (
            ("check-density.py", "== notes.md\n7:600:120\n8:600"),
            ("check-hard-wrap.py", "\n9"),
            ("check-bullet-gap.py", "11\n12:missing blank line"),
        ):
            checker = write(tmp_path, name, f"#!/usr/bin/env python3\nprint({output!r})\nraise SystemExit(1)\n")
            checker.chmod(0o755)

        rows, _ = prose_checker.collect_rows(tmp_path, "", "notes.md", {})

        assert rows == [("density", "7", "600c/120w"), ("hard-wrap", "9", ""), ("bullet-gap", "12", "")]
