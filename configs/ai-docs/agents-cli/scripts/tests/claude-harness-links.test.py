"""Checks the ~/.claude links a harness rename leaves behind.

The rename script runs on a throwaway copy of the repo with
a temp HOME. The install command is a stub written here.
It links ~/.claude entries into the renamed folder the way
install.sh does, so the real ./install.sh and the live
~/.claude are never touched.

The fixture helpers come from harness_rename_fixtures.py,
which the rename suite shares.

Usage:
  ./run-tests.py <this file>
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_rename_fixtures import (
    NEW_FOLDER, OLD_FOLDER, make_repo, run_git, run_rename,
    write_file,
)

LINKED_ENTRIES = ("skills", "scripts", "agents", "hooks", "settings.json")

LINKING_INSTALL = """#!/bin/sh
target="$PWD/configs/ai-docs/agents-cli"
mkdir -p "$HOME/.claude"
ln -sfn "$target/AGENTS.md" "$HOME/.claude/CLAUDE.md"
for entry in skills scripts agents hooks settings.json; do
    ln -sfn "$target/$entry" "$HOME/.claude/$entry"
done
"""


# A stub install that leaves the old folder named in a
# tracked file, as a reference the rewrite missed would.
OLD_NAME_LEAKING_INSTALL = LINKING_INSTALL + (
    "printf '%s\\n' \"see " + OLD_FOLDER
    + "/skills\" >> \"$PWD/README.md\"\n"
)


AGENTS_FILE_INSTALL = LINKING_INSTALL + (
    "printf 'x\\n' > \"$HOME/.claude/AGENTS.md\"\n"
)


def _make_linkable_repo(tmp_path):
    """A fixture repo with every entry the stub links."""
    repo = make_repo(tmp_path)
    old = repo / OLD_FOLDER
    for entry in ("skills", "agents", "hooks"):
        write_file(old / entry / "placeholder.md", "x\n")
    run_git(repo, "add", "-A")
    run_git(repo, "commit", "-q", "-m", "linkable entries")
    return repo


def _run_rename(tmp_path):
    repo = _make_linkable_repo(tmp_path)
    result, home = run_rename(
        repo, tmp_path, install_text=LINKING_INSTALL)
    assert result.returncode == 0, result.stderr
    return repo, home


class TestClaudeHomeLinks:
    def test_should_resolve_every_link_the_bootstrap_makes_under_the_claude_home_folder(self, tmp_path):
        repo, home = _run_rename(tmp_path)
        new_folder = (repo / NEW_FOLDER).resolve()

        links = sorted((home / ".claude").iterdir())

        assert [link.name for link in links] == sorted(
            ["CLAUDE.md", *LINKED_ENTRIES])
        for link in links:
            assert link.is_symlink(), link
            assert link.resolve().exists(), f"dangling: {link}"
            assert link.resolve().is_relative_to(new_folder), link

    def test_should_point_the_claude_global_instructions_link_at_the_shared_agents_md(self, tmp_path):
        repo, home = _run_rename(tmp_path)

        link = home / ".claude" / "CLAUDE.md"

        assert link.resolve() == (
            repo / NEW_FOLDER / "AGENTS.md").resolve()


class TestRenameVerifiesTheEndState:
    def test_should_fail_and_name_each_tracked_file_that_still_names_the_old_harness_folder(self, tmp_path):
        repo = _make_linkable_repo(tmp_path)

        result, _ = run_rename(
            repo, tmp_path, install_text=OLD_NAME_LEAKING_INSTALL)

        assert result.returncode == 1
        assert "README.md" in result.stderr

    def test_should_fail_and_name_an_agents_md_file_in_the_claude_home_folder(self, tmp_path):
        repo = _make_linkable_repo(tmp_path)

        result, home = run_rename(
            repo, tmp_path, install_text=AGENTS_FILE_INSTALL)

        assert result.returncode == 1
        assert str(home / ".claude" / "AGENTS.md") in result.stderr
