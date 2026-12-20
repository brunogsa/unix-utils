import importlib.util
import io
import json
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import pytest

from hook_cli import run_python_cli

HOOK = Path(__file__).resolve().parent.parent / "check-git-commands.py"
COMMIT_CHECKER = HOOK.parent / "lib" / "check-commit-subject-length.py"
BLOCK_FOOTER = "See the commit-standards skill."
ATTRIBUTION = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
TRAILER = f'-m "{ATTRIBUTION}"'
SUBJECT = "fix(hooks): tidy the git guard"
COMMIT = f'git commit -m "{SUBJECT}" {TRAILER}'
DIFF_CHECK = "git diff --cached --quiet"
ADD_CHAIN = f"{DIFF_CHECK} && git add notes.txt && {COMMIT}"
HUNK_CHAIN = f"{DIFF_CHECK} && git-hunk stage a1b2c3 d4e5f6 && {COMMIT}"


@pytest.fixture(scope="session")
def repo_template(tmp_path_factory):
    template = tmp_path_factory.mktemp("git-guard-repo")
    subprocess.run(["git", "init", "-q", "--template=", str(template)], check=True)
    (template / ".git" / "hooks").mkdir()
    for key, value in (("user.name", "Ada Lovelace"), ("user.email", "ada@example.com")):
        subprocess.run(["git", "-C", str(template), "config", key, value], check=True)
    (template / "notes.txt").write_text("first draft\n", encoding="utf-8")
    return template


@pytest.fixture
def repo(tmp_path, repo_template):
    shutil.copytree(repo_template, tmp_path, dirs_exist_ok=True)
    return tmp_path


@lru_cache(maxsize=1)
def load_guard():
    spec = importlib.util.spec_from_file_location("git_guard_under_test", HOOK)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load the guard from {HOOK}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_hook(command, cwd, extra_payload=None, env=None):
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd), **(extra_payload or {})}
    if env is None:
        return run_hook_in_process(payload, cwd)
    return subprocess.run(
        [sys.executable, str(HOOK)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=60,
        cwd=str(cwd),
        env=env,
    )


def run_guard_subprocess(command, **options):
    is_commit_check = command[:2] == [sys.executable, str(COMMIT_CHECKER)]
    text_capture = {"env": options.get("env"), "capture_output": True, "text": True}
    if is_commit_check and options == text_capture:
        return run_python_cli(COMMIT_CHECKER, *command[2:], env=options["env"])
    return subprocess.run(command, **options)


def run_hook_in_process(payload, cwd):
    guard = load_guard()
    stdout, stderr = io.StringIO(), io.StringIO()
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(cwd)
        patch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        patch.setattr(sys, "stdout", stdout)
        patch.setattr(sys, "stderr", stderr)
        patch.setattr(guard, "subprocess", SimpleNamespace(run=run_guard_subprocess))
        code = guard.main()
    return subprocess.CompletedProcess([sys.executable, str(HOOK)], code, stdout.getvalue(), stderr.getvalue())


def assert_allowed(result):
    assert result.returncode == 0, result.stderr


def assert_blocked(result):
    assert result.returncode == 2, result.stderr
    assert BLOCK_FOOTER in result.stderr, result.stderr
