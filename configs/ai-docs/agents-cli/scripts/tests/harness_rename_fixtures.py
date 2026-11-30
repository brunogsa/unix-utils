"""Fixtures for the suites that run the harness-folder rename.

Every run happens on a throwaway git repo built under tmp_path,
with a temp HOME. The script under test is copied into that repo
at its real relative path, because it finds the repo root from
its own file location. The install command is a stub written
by the test, so no test runs the real ./install.sh, touches
the live ~/.claude, or reads the live process list.

The old harness folder name is built from two parts so the
script's own reference sweep never rewrites this file.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_SOURCE = Path(__file__).parent.parent / "run-harness-folder-rename.py"
OLD_FOLDER = "configs/ai-docs/" + "claude"
NEW_FOLDER = "configs/ai-docs/agents-cli"
SCRIPT_RELATIVE = f"{OLD_FOLDER}/scripts/run-harness-folder-rename.py"

STUB_INSTALL = """#!/bin/sh
mkdir -p "$HOME/.claude"
ln -sfn "$PWD/configs/ai-docs/agents-cli/AGENTS.md" "$HOME/.claude/CLAUDE.md"
"""

FAILING_INSTALL = """#!/bin/sh
exit 1
"""

# A process list with no claude process, so a run that is not
# about the process check never sees one.
QUIET_PROCESS_LIST = "1 0 /sbin/launchd\n4100 1 /usr/bin/ssh-agent\n"

SETTINGS_BASE = {"hook": f"$HOME/unix-utils/{OLD_FOLDER}/hooks/guard.py"}

GIT_ENV = {
    "GIT_AUTHOR_NAME": "Test Author",
    "GIT_AUTHOR_EMAIL": "author@example.com",
    "GIT_COMMITTER_NAME": "Test Author",
    "GIT_COMMITTER_EMAIL": "author@example.com",
}


def run_git(repo, *args):
    return subprocess.run(
        ["git", *args], cwd=repo, capture_output=True, text=True,
        env={**os.environ, **GIT_ENV},
    )


def write_file(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def make_repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    run_git(repo, "init", "-q")
    write_file(repo / OLD_FOLDER / "CLAUDE.md", "# Global instructions\n")
    write_file(repo / OLD_FOLDER / "settings.json",
               json.dumps(SETTINGS_BASE, indent=2) + "\n")
    write_file(repo / "install.sh", f"# link ~/.claude/CLAUDE.md to {OLD_FOLDER}/CLAUDE.md\n")
    write_file(repo / "run-tests.py", f"ROOT = '{OLD_FOLDER}/scripts/tests'\n")
    write_file(repo / ".gitignore", f"{OLD_FOLDER}/scratch/\n")
    write_file(repo / "README.md", f"See {OLD_FOLDER}/CLAUDE.md and {OLD_FOLDER}/skills.\n")
    write_file(repo / "docs" / "notes.md", f"Harness lives in {OLD_FOLDER}.\n")
    (repo / SCRIPT_RELATIVE).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(SCRIPT_SOURCE, repo / SCRIPT_RELATIVE)
    run_git(repo, "add", "-A")
    run_git(repo, "commit", "-q", "-m", "fixture")
    return repo


def make_stub(tmp_path, text=STUB_INSTALL):
    stub = tmp_path / "stub-install.sh"
    stub.write_text(text, encoding="utf-8")
    stub.chmod(0o755)
    return stub


def make_fake_ps(tmp_path, listing):
    """A command that prints a fixed process list."""
    (tmp_path / "ps-listing.txt").write_text(listing, encoding="utf-8")
    fake = tmp_path / "fake-ps.sh"
    fake.write_text(
        f'#!/bin/sh\ncat "{tmp_path / "ps-listing.txt"}"\n', encoding="utf-8")
    fake.chmod(0o755)
    return fake


def run_rename(repo, tmp_path, install_text=STUB_INSTALL,
               process_list=QUIET_PROCESS_LIST, ps_cmd=None):
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    if ps_cmd is None:
        ps_cmd = str(make_fake_ps(tmp_path, process_list))
    result = subprocess.run(
        [sys.executable, str(repo / SCRIPT_RELATIVE),
         "--install-cmd", str(make_stub(tmp_path, install_text)),
         "--ps-cmd", ps_cmd],
        cwd=repo, capture_output=True, text=True,
        env={**os.environ, **GIT_ENV, "HOME": str(home)},
    )
    return result, home
