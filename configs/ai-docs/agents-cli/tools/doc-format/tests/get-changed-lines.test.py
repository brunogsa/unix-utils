"""Blackbox CLI tests for get-changed-lines.py.

The script's whole contract is "what does git say changed", so
every case builds its own throwaway git repo under pytest's
tmp_path.

Usage:
  ./run-tests.py <this file>
"""

import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "get-changed-lines.py"
sys.path.insert(0, str(SCRIPT.parents[2] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

EIGHT_LINES = "alpha\nbravo\ncharlie\ndelta\necho\nfoxtrot\ngolf\nhotel\n"


def run_cli(*args, cwd, edited_lines=None):
    env = {k: v for k, v in os.environ.items() if k != "DOC_STANDARDS_EDITED_LINES"}
    if edited_lines is None:
        return run_python_cli(SCRIPT, *args, cwd=cwd, env=env)
    env["DOC_STANDARDS_EDITED_LINES"] = edited_lines
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
    )


def git(repo, *args):
    """One git command in `repo`; stderr is dropped because a
    merge fixture stops on a conflict by design."""
    return subprocess.run(
        [
            "git", "-C", str(repo), "-c", "user.email=test@example.com", "-c", "user.name=test",
            "-c", "maintenance.auto=false", *args,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )


def new_repo(tmp_path, name):
    """An empty repo with a local identity, so the fixture
    commit never depends on the machine's global git config.
    resolve() matches the physical path git reports: on macOS
    /var is a link to /private/var."""
    repo = (tmp_path / name).resolve()
    repo.mkdir()
    git(repo, "init", "-q", "--template=", ".")
    return repo


def commit_file(repo, name, content):
    (repo / name).write_text(content, encoding="utf-8")
    git(repo, "add", "--", name)
    git(repo, "commit", "-q", "-m", "base")


def repo_with_base_file(tmp_path, name, file_name):
    """A repo whose single base commit holds the 8-line file,
    the shared ancestor every merge case branches from."""
    repo = new_repo(tmp_path, name)
    commit_file(repo, file_name, EIGHT_LINES)
    return repo


def edit_on_branch(repo, branch, file_name, content, message):
    git(repo, "checkout", "-q", "-b", branch)
    (repo / file_name).write_text(content, encoding="utf-8")
    git(repo, "commit", "-q", "-am", message)
    git(repo, "checkout", "-q", "-")


def merge_without_commit(repo, *branches):
    git(repo, "merge", "-q", "--no-ff", "--no-commit", *branches)


EDITED_BRAVO = "alpha\nBRAVO incoming\ncharlie\ndelta\necho\nfoxtrot\ngolf\nhotel\n"
EDITED_GOLF = "alpha\nbravo\ncharlie\ndelta\necho\nfoxtrot\nGOLF current\nhotel\n"


class TestBaselines:
    def test_should_report_every_line_of_an_untracked_file(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        (repo / "new.txt").write_text("one\ntwo\nthree\n", encoding="utf-8")

        result = run_cli("new.txt", cwd=repo)

        assert result.stdout == "1\n2\n3\n"

    def test_should_report_nothing_and_exit_0_for_an_unmodified_tracked_file(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        commit_file(repo, "base.txt", "one\ntwo\nthree\n")

        result = run_cli("base.txt", cwd=repo)

        assert (result.stdout, result.returncode) == ("", 0)

    def test_should_report_only_the_appended_lines_of_a_modified_tracked_file(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        commit_file(repo, "mod.txt", "one\ntwo\nthree\n")
        (repo / "mod.txt").write_text("one\ntwo\nthree\nfour\nfive\n", encoding="utf-8")

        result = run_cli("mod.txt", cwd=repo)

        assert result.stdout == "4\n5\n"

    def test_should_report_every_line_of_a_staged_but_uncommitted_new_file(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        git(repo, "commit", "-q", "--allow-empty", "-m", "base")
        (repo / "staged.txt").write_text("a\nb\n", encoding="utf-8")
        git(repo, "add", "staged.txt")

        result = run_cli("staged.txt", cwd=repo)

        assert result.stdout == "1\n2\n"

    def test_should_report_every_line_of_a_staged_new_file_unrelated_to_a_deleted_file(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        commit_file(repo, "removed.md", "alpha\nbravo\ncharlie\n")
        git(repo, "rm", "-q", "removed.md")
        (repo / "added.md").write_text("one\ntwo\nthree\n", encoding="utf-8")
        git(repo, "add", "added.md")

        result = run_cli("added.md", cwd=repo)

        assert result.stdout == "1\n2\n3\n"

    def test_should_count_a_final_line_with_no_newline_in_an_untracked_file(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        (repo / "bare.txt").write_text("one\ntwo", encoding="utf-8")

        result = run_cli("bare.txt", cwd=repo)

        assert result.stdout == "1\n2\n"

    def test_should_report_nothing_for_an_empty_untracked_file(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        (repo / "empty.txt").write_text("", encoding="utf-8")

        result = run_cli("empty.txt", cwd=repo)

        assert (result.stdout, result.returncode) == ("", 0)


class TestPathResolution:
    def test_should_resolve_a_file_reached_through_a_symlinked_directory(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        commit_file(repo, "mod.txt", "one\ntwo\n")
        (repo / "mod.txt").write_text("one\ntwo\nthree\n", encoding="utf-8")
        link = tmp_path / "repo-link"
        link.symlink_to(repo)

        result = run_cli("mod.txt", cwd=link)

        assert result.stdout == "3\n"

    def test_should_resolve_against_the_files_own_repo_when_invoked_from_an_unrelated_repo(self, tmp_path):
        invoker_repo = new_repo(tmp_path, "invoker")
        git(invoker_repo, "commit", "-q", "--allow-empty", "-m", "base")
        file_repo = new_repo(tmp_path, "target")
        commit_file(file_repo, "mod.txt", "one\ntwo\nthree\n")
        (file_repo / "mod.txt").write_text("one\ntwo\nthree\nfour\n", encoding="utf-8")

        result = run_cli(str(file_repo / "mod.txt"), cwd=invoker_repo)

        assert result.stdout == "4\n"

    def test_should_not_read_a_dash_leading_tracked_filename_as_an_option(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        commit_file(repo, "-dashfile.md", "one\ntwo\nthree\n")
        (repo / "-dashfile.md").write_text("one\ntwo\nthree\nfour\n", encoding="utf-8")

        result = run_cli("-dashfile.md", cwd=repo)

        assert (result.stdout, result.returncode) == ("4\n", 0)

    def test_should_not_read_a_dash_leading_untracked_filename_as_an_option(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        (repo / "-dashfile.md").write_text("one\ntwo\nthree\n", encoding="utf-8")

        result = run_cli("-dashfile.md", cwd=repo)

        assert result.stdout == "1\n2\n3\n"

    def test_should_run_directly_as_an_executable_script(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        (repo / "new.txt").write_text("one\n", encoding="utf-8")

        result = subprocess.run(
            [str(SCRIPT), "new.txt"], cwd=repo, capture_output=True, text=True
        )

        assert result.stdout == "1\n"


class TestRenames:
    def test_should_report_no_lines_for_a_rename_with_no_content_change(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        commit_file(repo, "old-name.md", "alpha\nbravo\ncharlie\ndelta\necho\nfoxtrot\n")
        git(repo, "mv", "old-name.md", "new-name.md")

        result = run_cli("new-name.md", cwd=repo)

        assert (result.stdout, result.returncode) == ("", 0)

    def test_should_report_only_the_edited_line_of_a_renamed_file(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        commit_file(repo, "old-name.md", "alpha\nbravo\ncharlie\ndelta\necho\nfoxtrot\n")
        git(repo, "mv", "old-name.md", "new-name.md")
        (repo / "new-name.md").write_text(
            "alpha\nbravo\nCHARLIE edited\ndelta\necho\nfoxtrot\n", encoding="utf-8"
        )

        result = run_cli("new-name.md", cwd=repo)

        assert result.stdout == "3\n"


class TestMerges:
    def test_should_report_only_the_line_written_during_a_merge_onto_a_rename_not_the_merged_branchs_edit(self, tmp_path):
        repo = repo_with_base_file(tmp_path, "repo", "old name.md")
        edit_on_branch(repo, "incoming", "old name.md", EDITED_BRAVO, "edit on incoming")
        git(repo, "mv", "old name.md", "new name.md")
        (repo / "new name.md").write_text(EDITED_GOLF, encoding="utf-8")
        git(repo, "commit", "-q", "-am", "rename and edit on current")
        merge_without_commit(repo, "incoming")
        with open(repo / "new name.md", "a", encoding="utf-8") as handle:
            handle.write("india written during the merge\n")

        result = run_cli("new name.md", cwd=repo)

        assert result.stdout == "9\n"

    def test_should_report_nothing_for_a_merge_onto_a_pure_rename_when_every_changed_line_came_from_the_merged_branch(self, tmp_path):
        repo = repo_with_base_file(tmp_path, "repo", "old-name.md")
        edit_on_branch(repo, "incoming", "old-name.md", EDITED_BRAVO, "edit on incoming")
        git(repo, "mv", "old-name.md", "new-name.md")
        git(repo, "commit", "-q", "-m", "rename on current")
        merge_without_commit(repo, "incoming")

        result = run_cli("new-name.md", cwd=repo)

        assert (result.stdout, result.returncode) == ("", 0)

    def test_should_report_only_the_line_written_during_an_octopus_merge_onto_a_rename(self, tmp_path):
        repo = repo_with_base_file(tmp_path, "repo", "old-name.md")
        edit_on_branch(
            repo,
            "second",
            "old-name.md",
            "alpha\nBRAVO second\ncharlie\ndelta\necho\nfoxtrot\ngolf\nhotel\n",
            "edit on second",
        )
        git(repo, "mv", "old-name.md", "new-name.md")
        git(repo, "commit", "-q", "-m", "rename on current")
        git(repo, "checkout", "-q", "-b", "first")
        (repo / "other.md").write_text("unrelated\n", encoding="utf-8")
        git(repo, "add", "other.md")
        git(repo, "commit", "-q", "-m", "unrelated file on first")
        git(repo, "checkout", "-q", "-")
        merge_without_commit(repo, "first", "second")
        git(repo, "rm", "-q", "old-name.md")
        (repo / "new-name.md").write_text(
            "alpha\nBRAVO second\ncharlie\ndelta\necho\nfoxtrot\ngolf\nhotel\n"
            "india written during the merge\n",
            encoding="utf-8",
        )
        git(repo, "add", "new-name.md")

        result = run_cli("new-name.md", cwd=repo)

        assert result.stdout == "9\n"

    def test_should_report_only_the_line_written_during_a_merge_from_a_branch_that_renamed_the_file(self, tmp_path):
        repo = repo_with_base_file(tmp_path, "repo", "old-name.md")
        git(repo, "checkout", "-q", "-b", "incoming")
        git(repo, "mv", "old-name.md", "new-name.md")
        (repo / "new-name.md").write_text(EDITED_BRAVO, encoding="utf-8")
        git(repo, "commit", "-q", "-am", "rename and edit on incoming")
        git(repo, "checkout", "-q", "-")
        (repo / "old-name.md").write_text(EDITED_GOLF, encoding="utf-8")
        git(repo, "commit", "-q", "-am", "edit on current")
        merge_without_commit(repo, "incoming")
        with open(repo / "new-name.md", "a", encoding="utf-8") as handle:
            handle.write("india written during the merge\n")

        result = run_cli("new-name.md", cwd=repo)

        assert result.stdout == "9\n"


class TestEditedLineSet:
    def test_should_report_only_the_named_lines_ascending_for_an_untracked_file(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        (repo / "notes.md").write_text("one\ntwo\nthree\nfour\n", encoding="utf-8")

        result = run_cli("notes.md", cwd=repo, edited_lines="4 2")

        assert result.stdout == "2\n4\n"

    def test_should_ignore_a_malformed_edited_line_set_and_report_every_line(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        (repo / "notes.md").write_text("one\ntwo\nthree\nfour\n", encoding="utf-8")

        result = run_cli("notes.md", cwd=repo, edited_lines="2;rm")

        assert result.stdout == "1\n2\n3\n4\n"

    def test_should_ignore_an_edited_line_set_with_no_digits(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        (repo / "notes.md").write_text("one\ntwo\n", encoding="utf-8")

        result = run_cli("notes.md", cwd=repo, edited_lines="   ")

        assert result.stdout == "1\n2\n"

    def test_should_list_a_repeated_edited_line_once(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        (repo / "notes.md").write_text("one\ntwo\nthree\n", encoding="utf-8")

        result = run_cli("notes.md", cwd=repo, edited_lines="3 1 3")

        assert result.stdout == "1\n3\n"

    def test_should_ignore_the_edited_line_set_for_a_tracked_file(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        commit_file(repo, "mod.txt", "one\ntwo\n")
        (repo / "mod.txt").write_text("one\ntwo\nthree\n", encoding="utf-8")

        result = run_cli("mod.txt", cwd=repo, edited_lines="1")

        assert result.stdout == "3\n"

    def test_should_honour_the_edited_line_set_for_a_staged_file_absent_from_head(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        commit_file(repo, "other.txt", "base\n")
        (repo / "staged.md").write_text("one\ntwo\nthree\nfour\n", encoding="utf-8")
        git(repo, "add", "staged.md")

        result = run_cli("staged.md", cwd=repo, edited_lines="4 2")

        assert result.stdout == "2\n4\n"

    def test_should_report_every_line_of_a_staged_new_file_when_no_edited_line_set_is_given(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        commit_file(repo, "other.txt", "base\n")
        (repo / "staged.md").write_text("one\ntwo\nthree\nfour\n", encoding="utf-8")
        git(repo, "add", "staged.md")

        result = run_cli("staged.md", cwd=repo)

        assert result.stdout == "1\n2\n3\n4\n"


class TestFailureScenarios:
    def test_should_exit_2_naming_the_file_when_it_is_missing(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        git(repo, "commit", "-q", "--allow-empty", "-m", "base")

        result = run_cli("missing.txt", cwd=repo)

        assert (result.returncode, result.stderr) == (
            2,
            "get-changed-lines.py: no such file: missing.txt\n",
        )

    def test_should_exit_2_when_the_file_is_outside_a_git_work_tree(self, tmp_path):
        plain_dir = tmp_path / "plain"
        plain_dir.mkdir()
        (plain_dir / "file.txt").write_text("x\n", encoding="utf-8")

        result = run_cli("file.txt", cwd=plain_dir)

        assert (result.returncode, result.stderr) == (
            2,
            "get-changed-lines.py: not inside a git work tree\n",
        )

    def test_should_exit_2_with_a_usage_line_when_given_no_argument(self, tmp_path):
        result = run_cli(cwd=tmp_path)

        assert (result.returncode, result.stderr) == (
            2,
            "usage: get-changed-lines.py <file>\n",
        )

    def test_should_exit_2_with_a_usage_line_when_given_two_arguments(self, tmp_path):
        result = run_cli("a.md", "b.md", cwd=tmp_path)

        assert (result.returncode, result.stderr) == (
            2,
            "usage: get-changed-lines.py <file>\n",
        )

    def test_should_report_nothing_and_fail_when_head_does_not_exist_yet(self, tmp_path):
        repo = new_repo(tmp_path, "repo")
        (repo / "staged.txt").write_text("a\nb\n", encoding="utf-8")
        git(repo, "add", "staged.txt")

        result = run_cli("staged.txt", cwd=repo)

        assert (result.stdout, result.returncode) == ("", 128)
        assert "Traceback" not in result.stderr


class TestHelp:
    @pytest.mark.parametrize("flag", ["--help", "-h"])
    def test_should_print_the_usage_to_stdout_and_exit_0_on_request(self, tmp_path, flag):
        result = run_cli(flag, cwd=tmp_path)

        assert (result.returncode, result.stderr) == (0, "")
        assert "get-changed-lines.py <file>" in result.stdout
