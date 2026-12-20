"""Shared fixtures for the check.py suites in this directory."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from perf_check_support import build_fake_home


@pytest.fixture
def fake_home(tmp_path):
    """A private HOME, so the live ~/.claude/agents dir never
    changes a test's result."""
    return build_fake_home(tmp_path)
