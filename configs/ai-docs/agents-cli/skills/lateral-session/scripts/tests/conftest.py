"""Shared fixtures for the lateral-session suite."""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lateral_session_support import Fakes, child_env


@pytest.fixture
def fakes(tmp_path):
    return Fakes(tmp_path)


@pytest.fixture
def outside_tmux_env(tmp_path, fakes):
    """The child environment with TMUX unset, a private HOME, an
    empty TMUX_TMPDIR and an empty nested-vendor dir."""
    for name in ("home", "no-tmux-server", "nested"):
        (tmp_path / name).mkdir()
    return child_env(home=tmp_path / "home", fakes=fakes,
                     socket_dir=tmp_path / "no-tmux-server", nested_dir=tmp_path / "nested")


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


@pytest.fixture
def handoff_sources(tmp_path):
    """A tasklist, a notes file, and a scratchpad holding a file
    and a nested file, under tmp_path/src."""
    source = tmp_path / "src"
    (source / "scratchpad" / "findings").mkdir(parents=True)
    (source / "tasklist.md").write_text("1. [Task] finish the parser\n", encoding="utf-8")
    (source / "notes.md").write_text("## Decisions\n- keep the cache - cheaper\n", encoding="utf-8")
    (source / "scratchpad" / "diff.txt").write_text("diff of ação\n", encoding="utf-8")
    (source / "scratchpad" / "findings" / "a.txt").write_text("deep finding\n", encoding="utf-8")
    return source


@pytest.fixture
def launch(env, fakes, repo_dir, prompt_file, handoff_sources):
    """Everything a launch inside tmux needs, in one place: the
    child environment, the fakes, the repo, the prompt, the
    hand-off sources and the test's own directory, which holds
    the repo."""
    return SimpleNamespace(env=env, fakes=fakes, repo=repo_dir, prompt=prompt_file,
                           sources=handoff_sources, root=repo_dir.parent)
