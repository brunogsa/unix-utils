import subprocess

import pytest


def git(repo, *arguments):
    subprocess.run(
        ["git", "-c", "user.name=Fixture", "-c", "user.email=fixture@example.com", *arguments],
        cwd=repo, check=True, capture_output=True,
    )


def new_repo(path):
    path.mkdir()
    git(path, "init", "--quiet", "--template=", "--initial-branch=main")
    (path / ".git/info").mkdir(exist_ok=True)
    (path / ".git/info/exclude").write_text("/.worktrees/\n*.local\nnode_modules/\n")
    git(path, "commit", "--allow-empty", "-m", "Start checkout")
    return path


@pytest.fixture(params=["primary", "invoice", "shipping"])
def selected_checkouts(tmp_path, request):
    primary = new_repo(tmp_path / "primary")
    roots = {"primary": primary}
    for name in ("invoice", "shipping"):
        checkout = primary / ".worktrees" / name
        git(primary, "worktree", "add", "--detach", str(checkout), "HEAD")
        roots[name] = checkout
    isolated = new_repo(tmp_path / "isolated")
    return request.param, isolated, roots
