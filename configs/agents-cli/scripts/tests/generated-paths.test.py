#!/usr/bin/env python3
"""Behavior suite for generated_paths.py: which changed files a
run's line count leaves out.

Every case builds a real git repo under tmp_path, so the
linguist-generated lookup runs against a real .gitattributes.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import generated_paths

# The global and system git configs are neutralized so this
# suite reads the same on a machine whose own config differs.
ISOLATED_GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
}


@pytest.fixture
def repo(tmp_path):
    subprocess.run(
        ["git", "init", "-q"], cwd=tmp_path, env=ISOLATED_GIT_ENV, check=True
    )
    return tmp_path


def count_lines(changed_lines_by_path, repo_root):
    """Sum a run's changed lines the way the capture will:
    only paths the module keeps."""
    kept = generated_paths.filter_included(list(changed_lines_by_path), repo_root)
    return sum(changed_lines_by_path[path] for path in kept)


def test_should_exclude_files_on_the_generated_file_and_lockfile_list_when_the_capture_counts_a_runs_lines(
    repo,
):
    changed = {"src/orders.ts": 340, "package-lock.json": 1842}

    assert count_lines(changed, repo) == 340


def test_should_still_count_a_generated_looking_file_that_is_on_no_list_and_not_marked_generated(
    repo,
):
    changed = {
        "src/orders.ts": 340,
        "src/api-client.gen.ts": 600,
        "package-lock.json": 1842,
    }

    assert count_lines(changed, repo) == 940


def test_should_exclude_a_path_marked_linguist_generated_in_gitattributes(repo):
    (repo / ".gitattributes").write_text("src/schema.out.ts linguist-generated\n")
    changed = {"src/orders.ts": 340, "src/schema.out.ts": 500}

    assert count_lines(changed, repo) == 340


def test_should_count_a_path_whose_linguist_generated_mark_is_switched_off(repo):
    (repo / ".gitattributes").write_text(
        "src/*.ts linguist-generated\nsrc/orders.ts -linguist-generated\n"
    )
    changed = {"src/orders.ts": 340, "src/schema.out.ts": 500}

    assert count_lines(changed, repo) == 340


def test_should_exclude_a_path_under_a_declared_generated_directory_prefix(repo):
    changed = {"src/orders.ts": 340, "dist/bundle.js": 900}

    assert count_lines(changed, repo) == 340


def test_should_exclude_a_lockfile_in_a_subdirectory(repo):
    changed = {"src/orders.ts": 340, "packages/web/yarn.lock": 700}

    assert count_lines(changed, repo) == 340


def test_should_keep_every_path_when_the_list_is_empty(repo):
    assert generated_paths.filter_included([], repo) == []
