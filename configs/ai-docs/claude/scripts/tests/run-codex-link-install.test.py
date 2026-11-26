import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "run-codex-link-install.py"

HARNESS = Path("configs/ai-docs/claude")
INSTRUCTIONS_SOURCE = HARNESS / "CLAUDE.md"
AGENTS_SOURCE = HARNESS / ".generated" / "codex-agents"
SKILLS_SOURCE = HARNESS / "skills"


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "unix-utils"
    (root / INSTRUCTIONS_SOURCE).parent.mkdir(parents=True)
    (root / INSTRUCTIONS_SOURCE).write_text("# Shared instructions\n")
    (root / AGENTS_SOURCE).mkdir(parents=True)
    (root / SKILLS_SOURCE).mkdir(parents=True)
    return root


@pytest.fixture
def home(tmp_path):
    folder = tmp_path / "home"
    folder.mkdir()
    return folder


def run_install(home, repo):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--home", str(home), "--repo", str(repo)],
        capture_output=True,
        text=True,
    )


def link_state(home):
    paths = [
        home / ".codex" / "AGENTS.md",
        home / ".codex" / "agents",
        home / ".agents" / "skills",
    ]
    return {str(p): (p.is_symlink(), p.readlink() if p.is_symlink() else None) for p in paths}


def test_should_link_the_codex_instructions_agents_and_skills_to_the_harness_folder(home, repo):
    result = run_install(home, repo)

    assert result.returncode == 0, result.stderr
    assert (home / ".codex" / "AGENTS.md").readlink() == repo / INSTRUCTIONS_SOURCE
    assert (home / ".codex" / "agents").readlink() == repo / AGENTS_SOURCE
    assert (home / ".agents" / "skills").readlink() == repo / SKILLS_SOURCE
    assert (home / ".codex" / "AGENTS.md").read_text() == "# Shared instructions\n"


def test_should_change_nothing_on_a_second_run(home, repo):
    run_install(home, repo)
    before = link_state(home)
    mtimes = {p: Path(p).lstat().st_mtime_ns for p in before}

    result = run_install(home, repo)

    assert result.returncode == 0, result.stderr
    assert link_state(home) == before
    assert {p: Path(p).lstat().st_mtime_ns for p in before} == mtimes
    assert list((home / ".codex").glob("*.bak-*")) == []


def test_should_replace_a_codex_side_regular_file_with_the_link_again_after_backing_it_up(home, repo):
    codex_folder = home / ".codex"
    codex_folder.mkdir()
    (codex_folder / "AGENTS.md").write_text("hand-edited instructions\n")

    result = run_install(home, repo)

    assert result.returncode == 0, result.stderr
    assert (codex_folder / "AGENTS.md").readlink() == repo / INSTRUCTIONS_SOURCE
    backups = list(codex_folder.glob("AGENTS.md.bak-*"))
    assert len(backups) == 1
    assert backups[0].read_text() == "hand-edited instructions\n"
    assert str(backups[0]) in result.stdout


def test_should_keep_the_backup_of_a_replaced_skills_file_and_print_its_path_beside_the_link(home, repo):
    agents_folder = home / ".agents"
    agents_folder.mkdir()
    (agents_folder / "skills").write_text("hand-made skills index\n")

    result = run_install(home, repo)

    assert result.returncode == 0, result.stderr
    assert (agents_folder / "skills").readlink() == repo / SKILLS_SOURCE
    (backup,) = agents_folder.glob("skills.bak-*")
    assert backup.read_text() == "hand-made skills index\n"
    assert f"backed up {agents_folder / 'skills'} to {backup}" in result.stdout.splitlines()
