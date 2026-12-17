"""Shared fixtures for the lateral-session suite."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lateral_session_support import Fakes, child_env


@pytest.fixture
def fakes(tmp_path):
    return Fakes(tmp_path)


@pytest.fixture
def outside_tmux_env(tmp_path, fakes, child_process_env):
    """The child environment with TMUX unset, a private HOME, an
    empty TMUX_TMPDIR and an empty nested-vendor dir."""
    for name in ("home", "no-tmux-server", "nested"):
        (tmp_path / name).mkdir()
    private_env = child_env(
        home=tmp_path / "home",
        fakes=fakes,
        socket_dir=tmp_path / "no-tmux-server",
        nested_dir=tmp_path / "nested",
    )
    return child_process_env(private_env)


@pytest.fixture
def env(outside_tmux_env, tmp_path):
    """outside_tmux_env plus a fake TMUX value naming a socket
    that does not exist, as a session inside tmux sees it."""
    return dict(outside_tmux_env, TMUX=f"{tmp_path}/no-tmux-server/default,4242,0", TMUX_PANE="%3")


@pytest.fixture
def repo_dir(tmp_path):
    directory = tmp_path / "repo"
    directory.mkdir()
    return directory


@pytest.fixture
def prompt_file(tmp_path):
    path = tmp_path / "prompt.txt"
    path.write_text("-- starts with dashes\nsecond line", encoding="utf-8")
    return path
