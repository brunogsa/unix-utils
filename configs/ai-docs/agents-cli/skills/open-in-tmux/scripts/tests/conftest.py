"""Shared fixtures for the open-in-tmux and diffview-in-tmux
suites in this directory."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from open_in_tmux_support import TmuxStub, child_env, inside_tmux


@pytest.fixture
def tmux(tmp_path):
    """The recording tmux stub, first on the child's PATH."""
    return TmuxStub(tmp_path)


@pytest.fixture
def socket_dir(tmp_path):
    """An empty TMUX_TMPDIR, so even a real tmux would find no
    server to reach."""
    directory = tmp_path / "no-tmux-server"
    directory.mkdir()
    return directory


@pytest.fixture
def env(tmp_path, tmux, socket_dir):
    """The child environment outside tmux, with a private
    HOME."""
    home = tmp_path / "home"
    home.mkdir()
    return child_env(home=home, stub=tmux, socket_dir=socket_dir)


@pytest.fixture
def session(env, tmux, socket_dir, tmp_path):
    """A caller inside tmux in pane %7, working in tmp_path: its
    child environment, the tmux stub, and its directory."""
    return SimpleNamespace(env=inside_tmux(env, socket_dir=socket_dir, pane="%7"), tmux=tmux, cwd=tmp_path)
