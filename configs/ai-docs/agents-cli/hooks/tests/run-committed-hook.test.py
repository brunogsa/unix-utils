"""pytest suite for run-committed-hook.py.

tdd-green-coder.md wires its hooks through this launcher because
~/.claude links the working tree: an uncommitted half-edit
to a hook would otherwise run in every live session.
"""

import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

HOOKS_DIR = Path(__file__).resolve().parents[1]
LAUNCHER = HOOKS_DIR / "run-committed-hook.py"
AGENTS_CLI = HOOKS_DIR.parents[1] if HOOKS_DIR.name == "mutants" else HOOKS_DIR.parent
AGENT_FILE = AGENTS_CLI / "agents" / "tdd-green-coder.md"

HOOK_NAME = "check-example.py"
HELPER_NAME = "example-helper.py"
CRASHING_SOURCE = "raise NameError(\"name 'itertools' is not defined\")\n"
GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Hook Fixture",
    "GIT_AUTHOR_EMAIL": "hook-fixture@example.com",
    "GIT_COMMITTER_NAME": "Hook Fixture",
    "GIT_COMMITTER_EMAIL": "hook-fixture@example.com",
}


def hook_source(helper_path: Path = Path(HELPER_NAME)) -> str:
    """A hook that loads its sibling by its own path and
    reports the sibling's version plus the payload's tool."""
    return (
        "import importlib.util\n"
        "import json\n"
        "import sys\n"
        "from pathlib import Path\n"
        f"HELPER = Path(__file__).resolve().parent / {helper_path.as_posix()!r}\n"
        "spec = importlib.util.spec_from_file_location('helper', HELPER)\n"
        "helper = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(helper)\n"
        "payload = json.loads(sys.stdin.read())\n"
        "print(json.dumps({'version': helper.VERSION, 'tool': payload['tool_name']}))\n"
    )


def helper_source(version: str) -> str:
    return f"VERSION = {version!r}\n"


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, env=GIT_ENV)


def commit_hooks(repo: Path, files: dict[str, str]) -> Path:
    """Init a repo holding hooks/<name> for each file, all
    committed, and return the hooks directory."""
    hooks_dir = repo / "hooks"
    hooks_dir.mkdir(parents=True)
    for name, source in files.items():
        (hooks_dir / name).write_text(source, encoding="utf-8")
    git(repo, "init", "--quiet", "--template=")
    git(repo, "add", "--all")
    git(repo, "-c", "maintenance.auto=false", "commit", "--quiet", "--no-verify", "--message", "add hooks")
    return hooks_dir


def commit_hook_with_tracked_shared_helper(repo: Path, helper_path: Path) -> Path:
    shared_helper = repo / "shared" / HELPER_NAME
    shared_helper.parent.mkdir(parents=True)
    shared_helper.write_text(helper_source("linked"), encoding="utf-8")
    hooks_dir = repo / "hooks"
    helper_link = hooks_dir / helper_path
    helper_link.parent.mkdir(parents=True)
    (hooks_dir / HOOK_NAME).write_text(hook_source(helper_path), encoding="utf-8")
    helper_link.symlink_to(os.path.relpath(shared_helper, helper_link.parent))
    git(repo, "init", "--quiet", "--template=")
    git(repo, "add", "--all")
    git(repo, "-c", "maintenance.auto=false", "commit", "--quiet", "--no-verify", "--message", "add hooks")
    return hooks_dir


@pytest.fixture(scope="session")
def committed_example_hook(tmp_path_factory):
    template = None

    def copy_committed_hook_repo(repo: Path) -> Path:
        nonlocal template
        if template is None:
            template = tmp_path_factory.mktemp("committed-example-hook") / "repo"
            commit_hooks(template, {HOOK_NAME: hook_source(), HELPER_NAME: helper_source("committed")})
        shutil.copytree(template, repo)
        return repo / "hooks"

    return copy_committed_hook_repo


def pretooluse_payload() -> dict:
    return {
        "hook_event_name": "PreToolUse",
        "tool_name": "Bash",
        "tool_input": {"command": "git status"},
    }


def stop_payload() -> dict:
    return {"hook_event_name": "Stop", "stop_hook_active": False}


def run_launcher(hook: Path, payload: dict, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(LAUNCHER), str(hook)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
        env=env or GIT_ENV,
    )


@pytest.fixture
def committed_hook_launcher():
    spec = importlib.util.spec_from_file_location("run-committed-hook", LAUNCHER)
    assert spec is not None and spec.loader is not None
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    return launcher


@pytest.fixture
def run_launcher_main(committed_hook_launcher, monkeypatch, capsys):
    def run(hook: Path, payload: dict, env: dict = GIT_ENV):
        with monkeypatch.context() as cli:
            cli.setattr(sys, "argv", [str(LAUNCHER), str(hook)])
            cli.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
            cli.setattr(sys, "path", sys.path.copy())
            cli.setattr(committed_hook_launcher, "GIT_ENV", env)
            exit_code = committed_hook_launcher.main()
        return exit_code, capsys.readouterr()

    return run


def get_hook_output(result: subprocess.CompletedProcess) -> dict:
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


class TestUncommittedEditRunsCommittedHook:
    def test_should_run_the_committed_hook_when_its_working_copy_crashes_at_import(
        self, tmp_path, committed_example_hook,
    ):
        hooks_dir = committed_example_hook(tmp_path / "repo")
        (hooks_dir / HOOK_NAME).write_text(CRASHING_SOURCE, encoding="utf-8")

        output = get_hook_output(run_launcher(hooks_dir / HOOK_NAME, pretooluse_payload()))

        assert output == {"version": "committed", "tool": "Bash"}

    def test_should_load_the_committed_sibling_when_only_the_sibling_has_an_uncommitted_edit(
        self, tmp_path, run_launcher_main, committed_example_hook,
    ):
        hooks_dir = committed_example_hook(tmp_path / "repo")
        (hooks_dir / HELPER_NAME).write_text(CRASHING_SOURCE, encoding="utf-8")

        exit_code, result = run_launcher_main(hooks_dir / HOOK_NAME, pretooluse_payload())

        assert exit_code == 0, result.err
        assert json.loads(result.out)["version"] == "committed"

    @pytest.mark.parametrize(
        "helper_path", [Path(HELPER_NAME), Path("helpers") / HELPER_NAME], ids=["top-level", "nested"],
    )
    def test_should_load_the_committed_target_when_a_helper_links_a_shared_file(
        self, tmp_path, run_launcher_main, helper_path,
    ):
        hooks_dir = commit_hook_with_tracked_shared_helper(tmp_path / "repo", helper_path)
        (hooks_dir / HOOK_NAME).write_text(CRASHING_SOURCE, encoding="utf-8")

        exit_code, result = run_launcher_main(hooks_dir / HOOK_NAME, pretooluse_payload())

        assert exit_code == 0, result.err
        assert json.loads(result.out) == {"version": "linked", "tool": "Bash"}

    def test_should_run_the_committed_hook_when_called_through_a_symlinked_home_dir(
        self, tmp_path, committed_example_hook,
    ):
        hooks_dir = committed_example_hook(tmp_path / "repo")
        (hooks_dir / HOOK_NAME).write_text(CRASHING_SOURCE, encoding="utf-8")
        linked_hooks_dir = tmp_path / "linked-hooks"
        linked_hooks_dir.symlink_to(hooks_dir)

        output = get_hook_output(run_launcher(linked_hooks_dir / HOOK_NAME, pretooluse_payload()))

        assert output["version"] == "committed"


def test_extracts_committed_files_with_the_explicit_tar_data_filter(
    tmp_path, committed_example_hook, committed_hook_launcher, monkeypatch,
):
    hooks_dir = committed_example_hook(tmp_path / "repo")
    snapshot_dir = tmp_path / "snapshot"
    extract = tarfile.TarFile.extract
    filters = {}

    def record_filter(archive, member, *args, **kwargs):
        filters[member.name] = kwargs.get("filter")
        return extract(archive, member, *args, **kwargs)

    monkeypatch.setattr(tarfile.TarFile, "extract", record_filter)
    monkeypatch.setattr(committed_hook_launcher, "GIT_ENV", GIT_ENV)

    committed_hook_launcher.extract_committed_hook_dir(hooks_dir, snapshot_dir)

    assert filters == {HOOK_NAME: "data", HELPER_NAME: "data"}
    assert (snapshot_dir / HOOK_NAME).read_bytes() == (hooks_dir / HOOK_NAME).read_bytes()


def git_failing_on(tmp_path: Path, subcommand: str) -> dict:
    """PATH whose git fails one subcommand with a generic
    fatal error and passes every other call on."""
    shim_dir = tmp_path / "git-shim"
    shim_dir.mkdir()
    shim = shim_dir / "git"
    shim.write_text(
        "#!/bin/sh\n"
        f'case " $* " in *" {subcommand} "*) echo "fatal: unable to read index" >&2; exit 128;; esac\n'
        f'exec {shutil.which("git")} "$@"\n',
        encoding="utf-8",
    )
    shim.chmod(0o755)
    return {**GIT_ENV, "PATH": f"{shim_dir}{os.pathsep}{GIT_ENV['PATH']}"}


def path_without_git(tmp_path: Path) -> dict:
    empty_dir = tmp_path / "no-git-bin"
    empty_dir.mkdir()
    return {**GIT_ENV, "PATH": str(empty_dir)}


def get_deny_reason(result: subprocess.CompletedProcess) -> str:
    decision = get_hook_output(result)["hookSpecificOutput"]
    assert decision["permissionDecision"] == "deny"
    return decision["permissionDecisionReason"]


class TestUnreadableCommittedHook:
    def test_should_deny_the_tool_call_when_the_committed_hook_of_an_edited_dir_cannot_be_read(
        self, tmp_path, run_launcher_main, committed_example_hook,
    ):
        hooks_dir = committed_example_hook(tmp_path / "repo")
        (hooks_dir / HOOK_NAME).write_text(CRASHING_SOURCE, encoding="utf-8")

        exit_code, result = run_launcher_main(
            hooks_dir / HOOK_NAME, pretooluse_payload(), env=git_failing_on(tmp_path, "archive")
        )

        assert exit_code == 0, result.err
        decision = json.loads(result.out)["hookSpecificOutput"]
        assert decision["permissionDecision"] == "deny"
        assert str(hooks_dir / HOOK_NAME) in decision["permissionDecisionReason"]

    def test_should_print_no_decision_for_a_stop_when_the_committed_hook_of_an_edited_dir_cannot_be_read(
        self, tmp_path, run_launcher_main, committed_example_hook,
    ):
        hooks_dir = committed_example_hook(tmp_path / "repo")
        (hooks_dir / HOOK_NAME).write_text(CRASHING_SOURCE, encoding="utf-8")

        exit_code, result = run_launcher_main(
            hooks_dir / HOOK_NAME, stop_payload(), env=git_failing_on(tmp_path, "archive")
        )

        assert result.out == ""
        assert exit_code != 0
        assert str(hooks_dir / HOOK_NAME) in result.err


class TestGitCannotTellWhetherHeadHoldsTheHook:
    def test_should_deny_the_tool_call_when_git_is_not_installed(self, tmp_path, committed_example_hook):
        hooks_dir = committed_example_hook(tmp_path / "repo")
        (hooks_dir / HOOK_NAME).write_text(CRASHING_SOURCE, encoding="utf-8")

        result = run_launcher(hooks_dir / HOOK_NAME, pretooluse_payload(), path_without_git(tmp_path))

        assert str(hooks_dir / HOOK_NAME) in get_deny_reason(result)

    def test_should_deny_the_tool_call_when_git_fails_to_inspect_the_repo_holding_the_hook(
        self, tmp_path, committed_example_hook,
    ):
        hooks_dir = committed_example_hook(tmp_path / "repo")
        (hooks_dir / HOOK_NAME).write_text(CRASHING_SOURCE, encoding="utf-8")

        result = run_launcher(hooks_dir / HOOK_NAME, pretooluse_payload(), git_failing_on(tmp_path, "rev-parse"))

        assert str(hooks_dir / HOOK_NAME) in get_deny_reason(result)

    def test_should_deny_the_tool_call_when_the_repo_holding_the_hook_has_no_commit_yet(self, tmp_path):
        hooks_dir = tmp_path / "repo" / "hooks"
        hooks_dir.mkdir(parents=True)
        (hooks_dir / HOOK_NAME).write_text(hook_source(), encoding="utf-8")
        (hooks_dir / HELPER_NAME).write_text(helper_source("never committed"), encoding="utf-8")
        git(tmp_path / "repo", "init", "--quiet")

        result = run_launcher(hooks_dir / HOOK_NAME, pretooluse_payload())

        assert str(hooks_dir / HOOK_NAME) in get_deny_reason(result)

    def test_should_deny_the_tool_call_when_the_hook_dir_links_a_git_dir_that_no_longer_exists(self, tmp_path):
        hooks_dir = tmp_path / "stale-worktree" / "hooks"
        hooks_dir.mkdir(parents=True)
        (hooks_dir / HOOK_NAME).write_text(hook_source(), encoding="utf-8")
        (hooks_dir / HELPER_NAME).write_text(helper_source("unchecked edit"), encoding="utf-8")
        (tmp_path / "stale-worktree" / ".git").write_text(f"gitdir: {tmp_path / 'removed-git-dir'}\n", encoding="utf-8")

        result = run_launcher(hooks_dir / HOOK_NAME, pretooluse_payload())

        assert str(hooks_dir / HOOK_NAME) in get_deny_reason(result)


class TestNoCommittedHook:
    def test_should_run_the_working_hook_when_its_dir_is_no_git_repo(self, tmp_path, run_launcher_main):
        hooks_dir = tmp_path / "hooks"
        hooks_dir.mkdir()
        (hooks_dir / HOOK_NAME).write_text(hook_source(), encoding="utf-8")
        (hooks_dir / HELPER_NAME).write_text(helper_source("installed copy"), encoding="utf-8")

        exit_code, result = run_launcher_main(hooks_dir / HOOK_NAME, pretooluse_payload())

        assert exit_code == 0, result.err
        assert json.loads(result.out) == {"version": "installed copy", "tool": "Bash"}

    def test_should_run_the_working_hook_when_the_hook_was_never_committed(self, tmp_path):
        hooks_dir = commit_hooks(tmp_path / "repo", {"README.md": "hooks\n"})
        (hooks_dir / HOOK_NAME).write_text(hook_source(), encoding="utf-8")
        (hooks_dir / HELPER_NAME).write_text(helper_source("new, untracked"), encoding="utf-8")

        output = get_hook_output(run_launcher(hooks_dir / HOOK_NAME, pretooluse_payload()))

        assert output["version"] == "new, untracked"


def frontmatter_command(event: str) -> str:
    """The command wired under hooks: <event>: in
    tdd-green-coder.md's frontmatter."""
    frontmatter = AGENT_FILE.read_text(encoding="utf-8").split("---\n")[1]
    match = re.search(rf"^  {event}:\n(?:^ {{4,}}.*\n)*?^ +command: \"(.+)\"$", frontmatter, re.MULTILINE)
    assert match, f"tdd-green-coder.md frontmatter wires no hooks: {event}: command"
    return match.group(1)


class TestAgentFileWiring:
    @pytest.mark.parametrize(
        ("event", "hook_name", "payload"),
        [
            ("PreToolUse", "check-tdd-green-coder-commit-evidence.py", pretooluse_payload()),
            ("Stop", "check-tdd-green-coder-report-files.py", {**stop_payload(), "tool_name": "none"}),
        ],
        ids=["commit-evidence", "report-files"],
    )
    def test_should_run_the_committed_hook_through_the_frontmatter_command_when_the_working_hook_crashes(
        self, tmp_path, event, hook_name, payload
    ):
        home = tmp_path / "home"
        hooks_dir = commit_hooks(home / ".claude", {hook_name: hook_source(), HELPER_NAME: helper_source("committed")})
        (hooks_dir / hook_name).write_text(CRASHING_SOURCE, encoding="utf-8")
        (hooks_dir / LAUNCHER.name).symlink_to(LAUNCHER)

        result = subprocess.run(
            ["bash", "-c", frontmatter_command(event)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            check=False,
            env={**GIT_ENV, "HOME": str(home)},
        )

        assert json.loads(result.stdout or "null") == {"version": "committed", "tool": payload["tool_name"]}
