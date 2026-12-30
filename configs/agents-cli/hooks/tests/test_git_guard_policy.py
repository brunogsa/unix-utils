import importlib.util
import io
import json
import shlex
import sys
from importlib import import_module
from pathlib import Path
from subprocess import CompletedProcess, run
from unittest.mock import Mock, call

import pytest


HOOKS_DIR = Path(__file__).resolve().parents[1]
SHELL_MODULE_PATH = Path("lib", "git_guard_shell.py")
FORMS_MODULE_PATH = Path("lib", "git_guard_forms.py")
COMMIT_SUBJECT = "docs: Update the project notes"
CLAUDE_TRAILER = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"


@pytest.fixture
def git_guard_shell(monkeypatch):
    monkeypatch.syspath_prepend(str(HOOKS_DIR))
    shell = import_module("lib.git_guard_shell")
    shell_file = shell.__file__
    assert shell_file is not None
    assert Path(shell_file).resolve() == (HOOKS_DIR / SHELL_MODULE_PATH).resolve()
    return shell


@pytest.fixture
def guard(git_guard_shell, monkeypatch):
    path = HOOKS_DIR / "check-git-commands.py"
    spec = importlib.util.spec_from_file_location("check-git-commands", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    stock_hooks_dir = path.resolve().parent
    shell_file = module.shell.__file__
    assert shell_file is not None
    assert Path(shell_file).resolve() == (stock_hooks_dir / SHELL_MODULE_PATH).resolve()
    stock_forms_file = module.forms.__file__
    assert stock_forms_file is not None
    assert Path(stock_forms_file).resolve() == (stock_hooks_dir / FORMS_MODULE_PATH).resolve()
    forms = import_module("lib.git_guard_forms")
    forms_file = forms.__file__
    assert forms_file is not None
    assert Path(forms_file).resolve() == (HOOKS_DIR / FORMS_MODULE_PATH).resolve()
    monkeypatch.setattr(module, "shell", git_guard_shell)
    monkeypatch.setattr(module, "parse_args", git_guard_shell.parse_args)
    monkeypatch.setattr(module, "forms", forms)
    monkeypatch.setattr(module, "FORM_CHECKS", {**module.FORM_CHECKS, **forms.FORM_CHECKS})
    return module


@pytest.fixture
def inspect_git_command(guard, monkeypatch, capsys, tmp_path):
    def inspect(command):
        payload = {"cwd": str(tmp_path), "tool_input": {"command": command}}
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        status = guard.main()
        return status, capsys.readouterr().err

    return inspect


@pytest.mark.parametrize("subcommand", ["diff", "stash show"])
def test_inspection_blocks_options_that_write_files(guard, monkeypatch, capsys, tmp_path, subcommand):
    payload = {
        "tool_input": {"command": f"git {subcommand} --output=patch.txt"},
        "cwd": str(tmp_path),
    }
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    assert guard.main() == 2
    assert "option --output is not allowed" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["git status --short", "git stash list", "git-hunk list"])
def test_allows_standalone_read_commands(guard, monkeypatch, capsys, tmp_path, command):
    payload = {"tool_input": {"command": command}, "cwd": str(tmp_path)}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))

    assert guard.main() == 0
    assert capsys.readouterr().err == ""


def test_allows_legacy_config_get(inspect_git_command):
    status, error = inspect_git_command("git config --get user.email")

    assert status == 0, error


@pytest.mark.parametrize(
    ("command", "rule"),
    [
        pytest.param(
            "git status -- *",
            "a guarded git command names only literal branches, paths or hunks: quote or drop the glob",
            id="unquoted-glob",
        ),
        pytest.param(
            "git add $(printf notes.txt)",
            "a guarded git command word holds a $( ) or backtick command substitution, which the shell runs"
            " before git starts: single-quote the value so the shell passes it literally",
            id="command-substitution",
        ),
    ],
)
def test_non_literal_words_are_rejected_with_their_specific_rule(inspect_git_command, command, rule):
    status, error = inspect_git_command(command)

    assert status == 2
    assert error.partition("\n")[0] == f"git guard: {rule}."


def test_standalone_commit_checks_attribution_for_the_calling_vendor(guard, monkeypatch, tmp_path):
    command = shlex.join([
        "git", "commit", "-m", "test: Verify Git attribution",
        "-m", "Co-Authored-By: Codex Sol 6.2 <noreply@openai.com>",
    ])
    validate = Mock(side_effect=[CompletedProcess([], 0, "attributed\n"), CompletedProcess([], 0, "")])
    monkeypatch.setattr(guard, "run_lib", validate)

    guard.check(command, str(tmp_path), "codex")

    assert validate.call_args_list == [
        call(["--attributed", command], str(tmp_path), "codex"),
        call([command], str(tmp_path), "codex"),
    ]


@pytest.fixture
def commit_message_file(tmp_path):
    run(["git", "init", "-q", str(tmp_path)], check=True)
    message_file = tmp_path / "commit-message.txt"
    message_file.write_text(f"{COMMIT_SUBJECT}\n\n{CLAUDE_TRAILER}\n", encoding="utf-8")
    return message_file.name


@pytest.mark.parametrize("message_option", ["-F", "--file"])
def test_blocks_unreviewed_working_copies_with_a_message_file(inspect_git_command, commit_message_file, message_option):
    command = shlex.join(["git", "commit", "-q", message_option, commit_message_file, "--", "draft notes.txt", "guide.md"])

    status, error = inspect_git_command(command)

    assert status == 2, error
    assert "commit-owned.py" in error


@pytest.mark.parametrize(
    ("paths", "reason"),
    [
        pytest.param((), "git commit -- needs at least one named path", id="no-path-after-separator"),
        pytest.param(
            ("guide.md", "../notes.txt"), "../notes.txt is not a named path inside the repository",
            id="second-path-outside-repository",
        ),
    ],
)
def test_blocks_invalid_named_commit_paths(inspect_git_command, paths, reason):
    command = shlex.join(["git", "commit", "-m", COMMIT_SUBJECT, "-m", CLAUDE_TRAILER, "--", *paths])

    status, error = inspect_git_command(command)

    assert status == 2
    assert error.partition("\n")[0] == f"git guard: {reason}."


def test_blocks_committing_a_named_path_in_a_runtime_folder(inspect_git_command):
    path = "configs/agents-cli/skills/watch-pr/watch-state/session.json"
    command = shlex.join(["git", "commit", "-m", COMMIT_SUBJECT, "-m", CLAUDE_TRAILER, "--", path])

    status, error = inspect_git_command(command)

    assert status == 2
    assert f"{path} is inside a gitignored runtime folder" in error


def test_blocks_a_commit_with_a_runtime_file_already_staged(inspect_git_command, tmp_path):
    run(["git", "init", "-q", str(tmp_path)], check=True)
    staged_path = "configs/agents-cli/skills/watch-pr/watch-state/session.json"
    runtime_file = tmp_path / staged_path
    runtime_file.parent.mkdir(parents=True)
    runtime_file.write_text("{}\n", encoding="utf-8")
    run(["git", "-C", str(tmp_path), "add", staged_path], check=True)
    command = shlex.join(["git", "commit", "-m", COMMIT_SUBJECT, "-m", CLAUDE_TRAILER])

    status, error = inspect_git_command(command)

    assert status == 2
    assert error.partition("\n")[0] == (
        f"git guard: {staged_path} is staged inside a gitignored runtime folder"
        " that holds work-repo data; unstage it."
    )


@pytest.fixture
def clone_paths(tmp_path, monkeypatch):
    source = tmp_path / "repository"
    source.mkdir()
    transport = tmp_path / "helper::repository"
    transport.mkdir()
    local_file = tmp_path / "not-a-repository"
    local_file.write_text("file\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    return {
        "source": str(source),
        "destination": str(tmp_path / "clone"),
        "transport": str(transport),
        "file": str(local_file),
        "missing": str(tmp_path / "missing"),
    }


@pytest.mark.parametrize(
    ("arguments", "is_allowed"),
    [
        pytest.param(("https://github.com/acme/project.git",), True, id="https-without-destination"),
        pytest.param(
            ("--no-checkout", "--no-recurse-submodules", "https://github.com/acme/project.git", "clone"),
            True, id="https-with-relative-destination-and-allowed-options",
        ),
        pytest.param(("--bare", "{source}", "{destination}"), True, id="absolute-local-bare"),
        pytest.param(("{source}", "{destination}"), True, id="absolute-local"),
        pytest.param((), False, id="no-source"),
        pytest.param(
            ("https://github.com/acme/project.git", "clone", "extra"), False, id="https-with-extra-operand",
        ),
        pytest.param(("--bare", "https://github.com/acme/project.git"), False, id="https-bare"),
        pytest.param(("{source}",), False, id="local-without-destination"),
        pytest.param(("{source}", "{destination}", "extra"), False, id="local-with-extra-operand"),
        pytest.param(("repository", "{destination}"), False, id="relative-existing-local-source"),
        pytest.param(("{source}", "clone"), False, id="relative-local-destination"),
        pytest.param(("{transport}", "{destination}"), False, id="local-path-with-transport-separator"),
        pytest.param(("{missing}", "{destination}"), False, id="missing-absolute-source"),
        pytest.param(("{file}", "{destination}"), False, id="absolute-source-is-file"),
    ],
)
def test_checks_https_and_absolute_local_clone_forms(inspect_git_command, clone_paths, arguments, is_allowed):
    command = shlex.join(["git", "clone", *(arg.format(**clone_paths) for arg in arguments)])

    status, error = inspect_git_command(command)

    if is_allowed:
        assert status == 0, error
        assert error == ""
    else:
        assert status == 2
        assert error.partition("\n")[0] == (
            "git guard: git clone takes one HTTPS repository URL and an optional destination directory,"
            " or an existing absolute local repository and an absolute destination directory."
        )


def test_blocks_committing_a_named_script_without_the_execute_bit(inspect_git_command, tmp_path):
    script = tmp_path / "update-report.py"
    script.write_text("#!/usr/bin/env python3\n", encoding="utf-8")
    script.chmod(0o644)
    command = shlex.join(["git", "commit", "-m", COMMIT_SUBJECT, "-m", CLAUDE_TRAILER, "--", script.name])

    status, error = inspect_git_command(command)

    assert status == 2
    assert f"{script.name} starts with a #! shebang but lacks the execute bit" in error


def test_blocks_named_commit_paths_when_the_chain_already_stages_files(inspect_git_command):
    commit = shlex.join(["git", "commit", "-m", COMMIT_SUBJECT, "-m", CLAUDE_TRAILER, "--", "draft notes.txt"])

    status, error = inspect_git_command(f"git diff --cached --quiet && git add guide.md && {commit}")

    assert status == 2
    assert error.partition("\n")[0] == "git guard: the chain stages with git add, so its commit names no paths."


@pytest.mark.parametrize(
    "move_arguments",
    [
        pytest.param((".gitignore", "gitignore.backup"), id="ordinary-file-whose-name-starts-with-dot-git"),
        pytest.param(("-n", "-v", "notes.txt", "draft.txt", "archive/"), id="multiple-sources-with-short-options"),
        pytest.param(("--dry-run", "--verbose", "notes.txt", "draft.txt"), id="long-options"),
        pytest.param(("notes.txt", "--", "-final.txt"), id="dash-leading-name-after-separator"),
    ],
)
def test_allows_moves_with_ordinary_paths(inspect_git_command, move_arguments):
    status, error = inspect_git_command(shlex.join(["git", "mv", *move_arguments]))

    assert status == 0, error


@pytest.mark.parametrize("force_option", ["--force", "-fv"])
def test_blocks_moves_that_can_overwrite_an_existing_destination(inspect_git_command, force_option):
    status, error = inspect_git_command(f"git mv {force_option} notes.txt draft.txt")

    assert status == 2
    assert error.partition("\n")[0] == (
        "git guard: git mv -f can overwrite an existing destination and lose the untracked file there;"
        " move the destination aside first, then run git mv without -f."
    )


def test_blocks_moves_with_an_unsupported_long_option(inspect_git_command):
    status, error = inspect_git_command("git mv --no-force notes.txt draft.txt")

    assert status == 2
    assert error.partition("\n")[0] == "git guard: option --no-force is not allowed for git mv."


def test_blocks_a_move_without_a_destination(inspect_git_command):
    status, error = inspect_git_command("git mv -- notes.txt")

    assert status == 2
    assert error.partition("\n")[0] == (
        "git guard: git mv takes a source and a destination, or several sources and a destination folder."
    )


def test_blocks_moving_repository_metadata(inspect_git_command):
    source = "archive/../.GIT/description"

    status, error = inspect_git_command(f"git mv {source} notes.txt")

    assert status == 2
    assert f"git mv path {source} is inside .git" in error


def test_isolated_inspection_delegates_to_review_policy(guard, monkeypatch, tmp_path):
    def review_violation(**request):
        assert request == {"subcommand": "show", "args": ["--stat"], "git_dir": str(tmp_path)}
        return "isolated review denied", None

    monkeypatch.setattr(guard.review_policy, "get_review_git_violation", review_violation)
    segment = [*guard.shell.ISOLATED_GIT_ENV, "git", "-C", str(tmp_path), "show", "--stat"]

    with pytest.raises(guard.Blocked, match="isolated review denied"):
        guard.check_standalone(segment=segment, base_dir=str(tmp_path), vendor="claude")


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("git status && git log --oneline", [["git", "status"], ["git", "log", "--oneline"]]),
        ('git log --grep "two words"', [["git", "log", "--grep", "two words"]]),
        ('git log --grep "$SEARCH_TERM"', [["git", "log", "--grep", None]]),
        ("git log -- *.py", [["git", "log", "--", None]]),
        ('git log -- "*.py"', [["git", "log", "--", "*.py"]]),
        ("git status && printf done", None),
        ("git status | git diff", None),
        ("git status; git diff", None),
        ("LANG=C git status", None),
    ],
)
def test_git_chain_requires_only_literal_git_steps(git_guard_shell, command, expected):
    statements = git_guard_shell.get_statements(command)

    assert statements is not None
    assert git_guard_shell.chain_words(statements, command.encode()) == expected


def test_parse_args_keeps_a_lone_dash_as_a_positional_operand(git_guard_shell):
    assert git_guard_shell.parse_args(["-"]) == ([], ["-"], None)


def test_parse_args_preserves_the_symbolic_ref_short_flag(git_guard_shell):
    args = ["--short", "HEAD"]

    assert git_guard_shell.parse_args(args, flags={"--short"}) == (["--short"], ["HEAD"], None)


def test_parse_args_consumes_the_value_after_a_valued_option(git_guard_shell):
    args = ["--message", "-w", "release-notes.md"]

    assert git_guard_shell.parse_args(args, valued={"--message"}) == (["--message"], ["release-notes.md"], None)


@pytest.mark.parametrize(
    "argument",
    [
        pytest.param("--message", id="missing-value"),
        pytest.param("--message=Release notes", id="attached-value"),
    ],
)
def test_parse_args_rejects_a_valued_option_without_a_separate_value(git_guard_shell, argument):
    with pytest.raises(ValueError) as failure:
        git_guard_shell.parse_args([argument], valued={"--message"})

    assert str(failure.value) == f"option {argument} is not allowed"
