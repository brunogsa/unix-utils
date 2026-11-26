"""Checks the ~/.claude links a harness rename leaves behind.

The rename script runs on a throwaway copy of the repo with
a temp HOME. The install command is a stub written here.
It links ~/.claude entries into the renamed folder the way
install.sh does, so the real ./install.sh and the live
~/.claude are never touched.

The fixture helpers come from the sibling rename suite.
It is loaded by file path, because a name with dots and
dashes is not importable.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
from pathlib import Path

_RENAME_SUITE = Path(__file__).parent / "run-harness-folder-rename.test.py"
_spec = importlib.util.spec_from_file_location("rename_suite", _RENAME_SUITE)
if _spec is None or _spec.loader is None:
    raise ImportError(f"cannot load the rename suite from {_RENAME_SUITE}")
rename_suite = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rename_suite)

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
    "printf '%s\\n' \"see " + rename_suite.OLD_FOLDER
    + "/skills\" >> \"$PWD/README.md\"\n"
)


AGENTS_FILE_INSTALL = LINKING_INSTALL + (
    "printf 'x\\n' > \"$HOME/.claude/AGENTS.md\"\n"
)


def _make_linkable_repo(tmp_path):
    """A fixture repo with every entry the stub links."""
    repo = rename_suite._make_repo(tmp_path)
    old = repo / rename_suite.OLD_FOLDER
    for entry in ("skills", "agents", "hooks"):
        rename_suite._write(old / entry / "placeholder.md", "x\n")
    rename_suite._git(repo, "add", "-A")
    rename_suite._git(repo, "commit", "-q", "-m", "linkable entries")
    return repo


def _run_rename(tmp_path):
    repo = _make_linkable_repo(tmp_path)
    result, home = rename_suite._run(
        repo, tmp_path, install_text=LINKING_INSTALL)
    assert result.returncode == 0, result.stderr
    return repo, home


class TestClaudeHomeLinks:
    def test_should_resolve_every_link_the_bootstrap_makes_under_the_claude_home_folder(self, tmp_path):
        repo, home = _run_rename(tmp_path)
        new_folder = (repo / rename_suite.NEW_FOLDER).resolve()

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
            repo / rename_suite.NEW_FOLDER / "AGENTS.md").resolve()


class TestRenameVerifiesTheEndState:
    def test_should_fail_and_name_each_tracked_file_that_still_names_the_old_harness_folder(self, tmp_path):
        repo = _make_linkable_repo(tmp_path)

        result, _ = rename_suite._run(
            repo, tmp_path, install_text=OLD_NAME_LEAKING_INSTALL)

        assert result.returncode == 1
        assert "README.md" in result.stderr

    def test_should_fail_and_name_an_agents_md_file_in_the_claude_home_folder(self, tmp_path):
        repo = _make_linkable_repo(tmp_path)

        result, home = rename_suite._run(
            repo, tmp_path, install_text=AGENTS_FILE_INSTALL)

        assert result.returncode == 1
        assert str(home / ".claude" / "AGENTS.md") in result.stderr
