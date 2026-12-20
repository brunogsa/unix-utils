import os

import pytest


def _private_process_environment(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    environment = {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin", "HOME": str(home)}
    if "COVERAGE_PROCESS_CONFIG" in os.environ:
        environment["COVERAGE_PROCESS_CONFIG"] = os.environ["COVERAGE_PROCESS_CONFIG"]
    return environment


@pytest.fixture
def environment(tmp_path):
    return _private_process_environment(tmp_path)


def private_git_environment(tmp_path):
    return {
        **_private_process_environment(tmp_path),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Ana Souza",
        "GIT_AUTHOR_EMAIL": "ana.souza@example.com",
        "GIT_COMMITTER_NAME": "Ana Souza",
        "GIT_COMMITTER_EMAIL": "ana.souza@example.com",
    }


@pytest.fixture
def git_environment(tmp_path):
    return private_git_environment(tmp_path)
