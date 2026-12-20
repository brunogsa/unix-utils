import shutil
import subprocess


def git(repo, *args, check=False):
    return subprocess.run(
        [
            "git", "-C", str(repo), "-c", "user.email=test@example.com", "-c", "user.name=test",
            "-c", "maintenance.auto=false", *args,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=check,
    )


def new_repo(tmp_path, name="repo"):
    repo = (tmp_path / name).resolve()
    template = tmp_path.parent / "document-checker-empty-repo"
    if not template.exists():
        template.mkdir()
        git(template, "init", "-q", "--template=", ".", check=True)
    shutil.copytree(template, repo)
    return repo
