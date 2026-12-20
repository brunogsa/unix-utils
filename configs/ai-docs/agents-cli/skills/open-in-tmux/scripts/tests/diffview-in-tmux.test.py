"""diffview-in-tmux.py: open neovim's Diffview against a ref in
a vertical split, resolving the base branch when no ref is
given.

Every fixture builds throwaway git repos under tmp_path with a
private HOME, and tmux is the recording stub.
"""

import json
import shlex
import subprocess
import sys

import pytest
from open_in_tmux_support import DIFFVIEW_IN_TMUX, PANE_OPENED_REMINDER, inside_tmux, run_python_cli, run_script

IDENTITY = ("-c", "user.name=Ana Souza", "-c", "user.email=ana.souza@example.com", "-c", "commit.gpgsign=false")

NVIM_STUB = f"""#!{sys.executable}
import json, os, sys
with open(os.environ["NVIM_STUB_LOG"], "w", encoding="utf-8") as log:
    json.dump({{"cwd": os.getcwd(), "argv": sys.argv[1:]}}, log)
"""


def git(env, *arguments, cwd=None):
    return subprocess.run(["git", *IDENTITY, *arguments], env=env, cwd=cwd,
                          capture_output=True, text=True, check=True).stdout.strip()


def repo_on(env, path, branch):
    """A repo at path with one empty commit on branch."""
    git(env, "init", "-q", f"--initial-branch={branch}", str(path))
    git(env, "-C", str(path), "commit", "-q", "--allow-empty", "-m", f"First commit on {branch}")
    return path


def clone_with_lagging_local_main(env, scratch):
    """A clone whose local main sits one commit behind the
    origin/main it fetched, with origin/HEAD pointing at
    main."""
    origin, seed, clone = scratch / "origin.git", scratch / "seed", scratch / "clone"
    git(env, "init", "-q", "--bare", "--initial-branch=main", str(origin))
    repo_on(env, seed, "main")
    git(env, "-C", str(seed), "push", "-q", str(origin), "main")
    git(env, "clone", "-q", str(origin), str(clone))
    git(env, "-C", str(seed), "commit", "-q", "--allow-empty", "-m", "Upstream commit the clone's local main lacks")
    git(env, "-C", str(seed), "push", "-q", str(origin), "main")
    git(env, "-C", str(clone), "fetch", "-q", "origin")
    git(env, "-C", str(clone), "remote", "set-head", "origin", "-a")
    return clone


def run_diffview(*arguments, env, cwd):
    return run_script(DIFFVIEW_IN_TMUX, *arguments, env=env, cwd=cwd)


def printed_command(result):
    """The pane command open-in-tmux.py printed outside tmux,
    split the way the pane's shell will split it."""
    return shlex.split(result.stdout)


class TestBaseResolution:
    def test_diffs_against_origin_main_not_the_lagging_local_main_when_origin_head_points_at_main(
            self, env, tmp_path):
        clone = clone_with_lagging_local_main(env, tmp_path)

        result = run_diffview(env=env, cwd=clone)

        assert result.returncode == 2
        assert printed_command(result) == ["cd", str(clone), "&&", "nvim", "-c", "DiffviewOpen origin/main"]

    def test_falls_back_to_local_main_when_origin_head_points_at_a_remote_branch_that_no_longer_exists(
            self, env, tmp_path):
        repo = repo_on(env, tmp_path / "repo", "main")
        git(env, "-C", str(repo), "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")

        result = run_diffview(env=env, cwd=repo)

        assert result.returncode == 2
        assert printed_command(result)[-1] == "DiffviewOpen main"

    def test_falls_back_to_local_main_when_origin_head_is_unset(self, env, tmp_path):
        repo = repo_on(env, tmp_path / "repo", "main")

        result = run_diffview(env=env, cwd=repo)

        assert result.returncode == 2
        assert printed_command(result)[-1] == "DiffviewOpen main"

    def test_falls_back_to_local_master_when_there_is_no_origin_head_and_no_main(self, env, tmp_path):
        repo = repo_on(env, tmp_path / "repo", "master")

        result = run_diffview(env=env, cwd=repo)

        assert result.returncode == 2
        assert printed_command(result)[-1] == "DiffviewOpen master"


class TestExplicitRef:
    def test_diffs_against_the_given_ref_as_typed(self, env, tmp_path):
        repo = repo_on(env, tmp_path / "repo", "feature")
        git(env, "-C", str(repo), "commit", "-q", "--allow-empty", "-m", "Second commit on feature")

        result = run_diffview("HEAD~1", env=env, cwd=repo)

        assert result.returncode == 2
        assert printed_command(result)[-1] == "DiffviewOpen HEAD~1"

    def test_opens_in_the_repo_root_when_called_from_a_subdirectory(self, env, tmp_path):
        repo = repo_on(env, tmp_path / "repo", "main")
        subdirectory = repo / "src" / "auth"
        subdirectory.mkdir(parents=True)

        result = run_diffview("main", env=env, cwd=subdirectory)

        assert printed_command(result)[:2] == ["cd", str(repo)]


class TestInsideTmux:
    def test_opens_a_vertical_split_beside_the_callers_own_pane(self, env, tmux, socket_dir, tmp_path):
        repo = repo_on(env, tmp_path / "repo", "main")

        result = run_diffview(env=inside_tmux(env, socket_dir=socket_dir, pane="%7"), cwd=repo)

        assert result.returncode == 0
        assert result.stdout == PANE_OPENED_REMINDER
        [call] = tmux.calls()
        assert call[:6] == ["split-window", "-h", "-t", "%7", "-c", str(repo)]

    def test_pane_opens_nvim_in_a_repo_whose_path_holds_an_apostrophe(self, env, tmux, socket_dir, tmp_path):
        repo = repo_on(env, tmp_path / "Ana's repo", "main")
        nvim_log = tmp_path / "nvim-call.json"
        nvim = tmux.bin_dir / "nvim"
        nvim.write_text(NVIM_STUB)
        nvim.chmod(0o755)

        run_diffview(env=inside_tmux(env, socket_dir=socket_dir), cwd=repo)
        [call] = tmux.calls()
        subprocess.run(["/bin/sh", "-c", call[-1]], env=dict(env, NVIM_STUB_LOG=str(nvim_log)),
                       cwd=tmp_path, capture_output=True, timeout=30, check=False)

        assert json.loads(nvim_log.read_text()) == {"cwd": str(repo), "argv": ["-c", "DiffviewOpen main"]}


class TestFailure:
    def test_refuses_outside_a_git_work_tree(self, env, tmux, tmp_path):
        result = run_diffview(env=env, cwd=tmp_path)

        assert result.returncode == 1
        assert result.stderr == "Error: not inside a git work tree.\n"
        assert tmux.calls() == []

    def test_refuses_a_ref_that_names_no_commit(self, env, tmux, tmp_path):
        repo = repo_on(env, tmp_path / "repo", "main")

        result = run_diffview("no-such-branch", env=env, cwd=repo)

        assert result.returncode == 1
        assert result.stderr == "Error: ref does not resolve to a commit: no-such-branch\n"
        assert result.stdout == ""

    def test_refuses_an_existing_branch_whose_name_holds_a_vim_command_bar(self, env, tmux, tmp_path):
        repo = repo_on(env, tmp_path / "repo", "main")
        git(env, "-C", str(repo), "branch", "review|tabnew")

        result = run_diffview("review|tabnew", env=env, cwd=repo)

        assert result.returncode == 1
        assert result.stderr == (
            "Error: ref holds | or a newline, which Vim runs as a second command: review|tabnew\n"
        )
        assert tmux.calls() == []

    def test_refuses_when_no_base_branch_exists_and_no_ref_is_given(self, env, tmp_path):
        repo = repo_on(env, tmp_path / "repo", "trunk")

        result = run_diffview(env=env, cwd=repo)

        assert result.returncode == 1
        assert result.stderr == "Error: could not detect base branch (origin/HEAD, main, or master).\n"


@pytest.mark.parametrize("flag", ["--help", "-h"])
def test_help_prints_usage_on_stdout_and_exits_zero(env, tmp_path, flag):
    result = run_python_cli(DIFFVIEW_IN_TMUX, flag, env=env, cwd=tmp_path)

    assert result.returncode == 0
    assert result.stderr == ""
    assert "Usage:\n  diffview-in-tmux.py [<ref>]\n" in result.stdout
