"""Blackbox CLI tests for check-comment-format-regressions.py.

Fixtures: each test builds a throwaway git repo under tmp_path,
so enumeration runs against real git state instead of a mock.
One test reads this repo's own state instead, to run the gate
for real.

Usage:
  pytest configs/ai-docs/agents-cli/scripts/tests/\
check-comment-format-regressions.test.py
"""

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "check-comment-format-regressions.py"

# unix-utils repo root: this test file's own checkout,
# five levels above scripts/tests/.
REPO_ROOT = Path(__file__).resolve().parents[5]

TYPESCRIPT = (
    REPO_ROOT
    / "configs/ai-docs/agents-cli/tools/doc-format"
    / "node_modules/typescript"
)

# A comment line wider than the checker's 64-char WIDTH
# limit, so any file carrying it violates for one reason.
OVERWIDE_COMMENT = (
    "# this single comment line is deliberately far wider than the "
    "checker's sixty-four character limit\n"
)

CLEAN_SCRIPT = "#!/usr/bin/env bash\n# short comment, well under the limit\necho ok\n"


def _git(repo, *args):
    subprocess.run(
        ["git", "-c", "maintenance.auto=false", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )


@pytest.fixture(scope="module")
def repo_template(tmp_path_factory):
    """Return a fresh git repo with one committed clean shell
    script, so a test only has to add whatever file its own case
    is about."""
    repo = tmp_path_factory.mktemp("repo-template")
    _git(repo, "init", "--template=", "-q")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test")
    (repo / "clean.sh").write_text(CLEAN_SCRIPT, encoding="utf-8")
    _git(repo, "add", "clean.sh")
    _git(repo, "commit", "-qm", "seed")
    return repo


@pytest.fixture
def repo(tmp_path, repo_template):
    return shutil.copytree(repo_template, tmp_path / "repo")


def _commit(repo, relpath, content):
    path = repo / relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    _git(repo, "add", relpath)
    _git(repo, "commit", "-qm", f"add {relpath}")
    return path


def _run(repo, *, env=None):
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--repo-root", str(repo)],
        capture_output=True,
        text=True,
        env=env,
    )


def test_violation_in_a_file_fails_the_gate(repo):
    _commit(repo, "regressed.sh", f"#!/usr/bin/env bash\n{OVERWIDE_COMMENT}")
    result = _run(repo)

    assert result.returncode == 1
    assert "regressed.sh" in result.stdout


def test_untracked_new_file_is_scanned_by_the_gate(repo):
    """A brand-new file is where a regression most often
    arrives, and it is untracked right up to the commit that
    ships it - so leaving untracked files out of enumeration
    would blind the gate exactly when it matters most."""
    (repo / "arrival.sh").write_text(
        f"#!/usr/bin/env bash\n{OVERWIDE_COMMENT}", encoding="utf-8"
    )
    result = _run(repo)

    assert result.returncode == 1
    assert "arrival.sh" in result.stdout


def test_untracked_yml_file_is_scanned_by_the_gate(repo):
    """The checker lexes yaml, so the gate must find a .yml file
    too; a glob list frozen at the original four extensions
    never hands it one."""
    (repo / "arrival.yml").write_text(
        f"{OVERWIDE_COMMENT}key: value\n", encoding="utf-8"
    )
    result = _run(repo)

    assert result.returncode == 1
    assert "arrival.yml" in result.stdout


def test_reports_shell_comment_violations_without_node(tmp_path, repo):
    (repo / "overwide.sh").write_text(
        f"#!/usr/bin/env bash\n{OVERWIDE_COMMENT}", encoding="utf-8",
    )
    tools = tmp_path / "bin"
    tools.mkdir()
    git = shutil.which("git")
    assert git is not None
    (tools / "git").symlink_to(git)
    (tools / "python3").symlink_to(sys.executable)
    home = tmp_path / "home"
    home.mkdir()

    result = _run(repo, env={"HOME": str(home), "PATH": str(tools)})

    assert result.returncode == 1, result.stderr
    assert "overwide.sh" in result.stdout
    assert "WIDTH" in result.stdout
    assert result.stderr == ""


def _load_script():
    spec = importlib.util.spec_from_file_location("regressions", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "checker_body",
    ["raise SystemExit(1)", "raise SystemExit(0)"],
    ids=["checker exits non-zero", "checker prints no extensions"],
)
def test_unlistable_checker_extensions_abort_instead_of_scanning_nothing(
    tmp_path, monkeypatch, capsys, checker_body
):
    """An empty extension list would make git ls-files match no
    file and the gate pass over an empty corpus, which is the
    silent pass this gate exists to prevent."""
    fake = tmp_path / "fake-checker.py"
    fake.write_text(f"{checker_body}\n", encoding="utf-8")
    module = _load_script()
    monkeypatch.setattr(module, "CHECKER", fake)

    with pytest.raises(SystemExit) as raised:
        module.list_source_globs()

    assert raised.value.code == 2
    assert "--list-extensions" in capsys.readouterr().err


def test_tracked_file_deleted_from_the_worktree_is_skipped(repo):
    """git still lists a deleted-but-not-yet-committed file as
    tracked, and handing that path to the checker makes it
    exit 2 - an environment error dressed up as a violation.
    Mid-deletion is a normal working-tree state, so it must
    stay green."""
    (repo / "clean.sh").unlink()
    result = _run(repo)

    assert result.returncode == 0


@pytest.mark.skipif(
    not TYPESCRIPT.is_dir(),
    reason="check-comment-format.py needs typescript for .js/.ts files; "
    "run install.sh to bootstrap it",
)
def test_this_repo_passes_its_own_comment_format_gate():
    """The gate run for real, over this repo's own checkout."""
    result = subprocess.run(
        [sys.executable, str(SCRIPT)], capture_output=True, text=True
    )

    assert result.returncode == 0, result.stdout
