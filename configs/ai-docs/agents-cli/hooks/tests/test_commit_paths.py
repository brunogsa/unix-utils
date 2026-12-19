import os
from datetime import datetime, timezone
from importlib import import_module
from pathlib import Path

import pytest


@pytest.fixture
def commit_paths(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    return import_module("lib.tdd_commit_evidence.commit_paths")


@pytest.fixture
def isolated_repo(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parent))
    support = import_module("tdd_commit_evidence_test_support")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    return support.git_repo(tmp_path)


@pytest.mark.parametrize("command", [
    "git status",
    "git commit -m 'Unspecified paths'",
    "pwd",
    "git commit -m 'Unfinished",
    r"git commit -m 'Update guide' -- release\ notes.md",
    'git commit -m "Update guide" -- "$REPORT"',
])
def test_only_commits_with_readable_explicit_paths_supply_evidence(commit_paths, command):
    assert commit_paths.get_committed_paths(command) is None


def test_quoted_backslash_remains_part_of_the_literal_commit_path(commit_paths):
    command = r"git commit -m 'Update guide' -- 'release\notes.md'"
    assert commit_paths.get_committed_paths(command) == (None, [r"release\notes.md"])


def test_non_git_command_names_no_repository(commit_paths):
    assert commit_paths.get_directory_named_by_every_step("pwd") is None


@pytest.mark.parametrize("path", ["-draft", ":draft", "sub/../draft", "tests/*.py"])
def test_index_path_must_identify_one_literal_file(commit_paths, tmp_path, path):
    assert not commit_paths.is_literal_file_path(path, str(tmp_path))


@pytest.mark.parametrize("path", ["", "."])
def test_empty_path_cannot_identify_a_file_after_repository_disappears(commit_paths, tmp_path, path):
    assert not commit_paths.is_literal_file_path(path, str(tmp_path / "removed-repository"))


@pytest.mark.parametrize(("path", "is_test"), [
    ("pkg/tests/parser.py", True),
    ("pkg/src/parser.py", False),
    ("pkg/src/test_parser.py", True),
    ("pkg/src/tests", False),
])
def test_test_file_identification_reads_the_filename_or_test_directory(commit_paths, tmp_path, path, is_test):
    assert commit_paths.is_test_path(path, str(tmp_path)) is is_test


def test_directory_with_test_file_name_cannot_substitute_for_red(commit_paths, tmp_path):
    (tmp_path / "test_parser.py").mkdir()
    assert not commit_paths.is_test_path("test_parser.py", str(tmp_path))


def test_never_red_allows_unstaging_one_file_without_a_restore_hook(commit_paths, isolated_repo):
    problem = commit_paths.get_never_red_problem(
        isolated_repo / "evidence.md", "git restore --staged parser.py", str(isolated_repo)
    )
    assert problem is None


@pytest.mark.parametrize(("command", "has_cwd"), [
    ("git commit -m 'Test parser' -- tests/test_parser.py", False),
    ("git status", True),
])
def test_never_red_requires_readable_paths_in_a_known_repository(commit_paths, tmp_path, command, has_cwd):
    cwd = str(tmp_path) if has_cwd else None
    problem = commit_paths.get_never_red_problem(tmp_path / "evidence.md", command, cwd)
    assert "staged paths cannot be read off its text" in problem
    assert "`git diff --cached --quiet && git add <test paths> && git commit -m ...`" in problem
    assert "`git [-C <dir>] restore --staged <files>`" in problem


@pytest.mark.parametrize("directory_option", ["", "-C target "])
def test_never_red_rejects_a_directory_even_when_it_has_a_test_filename(commit_paths, tmp_path, directory_option):
    target = tmp_path / "target" if directory_option else tmp_path
    (target / "test_parser.py").mkdir(parents=True)
    command = f"git {directory_option}commit -m 'Test parser' -- test_parser.py"
    problem = commit_paths.get_never_red_problem(tmp_path / "evidence.md", command, str(tmp_path))
    assert "stages test_parser.py, which is no test file" in problem
    assert "record a RED entry for the unit that changes it" in problem


RED_FINISHED = datetime(2026, 11, 16, 14, 30, tzinfo=timezone.utc)


@pytest.mark.parametrize(("offset", "changed"), [(0, False), (2, False), (3, True)])
def test_red_proof_allows_only_edits_within_timestamp_slack(commit_paths, tmp_path, offset, changed):
    path = tmp_path / "parser.py"
    path.touch()
    timestamp = RED_FINISHED.timestamp() + offset
    os.utime(path, (timestamp, timestamp))
    assert commit_paths.is_changed_since(path, RED_FINISHED) is changed


def test_red_proof_cannot_date_a_missing_file(commit_paths, tmp_path):
    assert commit_paths.is_changed_since(tmp_path / "parser.py", RED_FINISHED)


def test_red_commit_without_a_known_repository_cannot_prove_staged_paths(commit_paths):
    problem = commit_paths.get_red_commit_paths_problem(
        "git commit -m 'Test parser' -- tests/test_parser.py", None, RED_FINISHED
    )
    assert "staged paths cannot be read off its text" in problem
    assert "`git diff --cached --quiet && git add <test and stub paths> && git commit -m ...`" in problem


@pytest.fixture
def red_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    for path in (repo / "parser.py", repo / "tests" / "parser.py"):
        path.touch()
        timestamp = RED_FINISHED.timestamp() - 10
        os.utime(path, (timestamp, timestamp))
    return repo


@pytest.mark.parametrize("path", ["fixtures", "outside.py"])
def test_red_commit_requires_each_path_to_be_a_file_inside_the_repository(commit_paths, red_repo, path):
    (red_repo / "fixtures").mkdir()
    outside = red_repo.parent / "outside.py"
    outside.touch()
    (red_repo / "outside.py").symlink_to(outside)
    command = f"git commit -m 'Test parser' -- tests/parser.py {path}"
    problem = commit_paths.get_red_commit_paths_problem(command, str(red_repo), RED_FINISHED)
    assert f"{path} is no literal file inside {red_repo}" in problem


def test_red_commit_dates_the_named_repository_instead_of_process_directory(commit_paths, red_repo, monkeypatch):
    process_directory = red_repo.parent / "process"
    (process_directory / "None" / "tests" / "parser.py").mkdir(parents=True)
    monkeypatch.chdir(process_directory)
    command = "git -C repo commit -m 'Test parser' -- tests/parser.py parser.py"
    assert commit_paths.get_red_commit_paths_problem(command, str(red_repo.parent), RED_FINISHED) is None


def test_red_commit_with_production_file_alone_has_no_test_proof(commit_paths, red_repo):
    problem = commit_paths.get_red_commit_paths_problem(
        "git commit -m 'Update parser' -- parser.py", str(red_repo), RED_FINISHED
    )
    assert problem == "but this call stages no test file"


def test_red_commit_rejects_stub_edited_after_the_red_run(commit_paths, red_repo):
    timestamp = RED_FINISHED.timestamp() + 10
    os.utime(red_repo / "parser.py", (timestamp, timestamp))
    problem = commit_paths.get_red_commit_paths_problem(
        "git commit -m 'Test parser' -- tests/parser.py parser.py", str(red_repo), RED_FINISHED
    )
    assert "parser.py changed after its RED run" in problem


@pytest.mark.parametrize(("arguments", "accepted"), [
    ([], False),
    (["-q"], False),
    (["-m"], False),
    (["-q", "--message"], False),
    (["--message=Update documentation"], True),
    (["--message=Update documentation", "--all"], False),
    (["--message=Update documentation", "--message=Add note"], True),
    (["-q", "-q", "-m", "Update documentation"], True),
    (["--message=Update documentation", "-q", "--all"], False),
])
def test_commit_message_options_require_at_least_one_message_and_no_other_options(commit_paths, arguments, accepted):
    assert commit_paths.is_message_only_commit(arguments) is accepted


@pytest.mark.parametrize("path", ["-notes.md", ":notes.md", "source.py", "notes.md", "*.md"])
def test_prose_paths_must_name_individual_documentation_files(commit_paths, tmp_path, path):
    (tmp_path / "notes.md").mkdir()
    assert not commit_paths.is_prose_path(path, str(tmp_path))


@pytest.mark.parametrize("command", ["git add README.md # note", r"git add release\ notes.md", "git add parser.py"])
def test_prose_exemption_rejects_ambiguous_or_non_documentation_staging(commit_paths, isolated_repo, command):
    assert not commit_paths.is_prose_only_call(command, str(isolated_repo))


def test_prose_exemption_requires_a_known_repository(commit_paths):
    assert not commit_paths.is_prose_only_call("git add README.md", None)


def test_prose_exemption_checks_the_repository_named_by_git(commit_paths, isolated_repo):
    command = f"git -C {isolated_repo.name} add README.md"
    assert commit_paths.is_prose_only_call(command, str(isolated_repo.parent))
    assert not commit_paths.is_prose_only_call("git add README.md", str(isolated_repo.parent))


def test_prose_exemption_refuses_repository_with_configured_program(commit_paths, isolated_repo):
    support = import_module("tdd_commit_evidence_test_support")
    support.git(isolated_repo, "config", "core.pager", "cat")
    command = f"git -C {isolated_repo.name} add README.md"
    assert not commit_paths.is_prose_only_call(command, str(isolated_repo.parent))
