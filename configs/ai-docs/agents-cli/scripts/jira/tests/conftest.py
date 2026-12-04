"""Shared fixtures for the jira.py suites in this directory."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from jira_support import FakeJira, jira_env


@pytest.fixture
def jira():
    """A fake Jira on 127.0.0.1 at a random port, stopped after
    the test."""
    server = FakeJira().start()
    yield server
    server.stop()


@pytest.fixture
def env(tmp_path, jira):
    """The child environment pointed at the fake Jira, with a
    private HOME."""
    home = tmp_path / "home"
    home.mkdir()
    return jira_env(home, jira.url)
