import importlib.util
import io
import subprocess
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from functools import lru_cache
from pathlib import Path


@lru_cache(maxsize=None)
def empty_repo_template(root, initialize):
    repo = Path(tempfile.mkdtemp(prefix="empty-git-repo-", dir=root))
    initialize(repo)
    return repo


def commit_base(repo, *options):
    subprocess.run(
        ["git", "-c", "user.email=test@example.com", "-c", "user.name=test",
         "-c", "maintenance.auto=false", "commit", "-q", *options, "-m", "base"],
        cwd=repo, check=True,
    )


def script_paths(filename):
    scripts_dir = Path(__file__).resolve().parent.parent
    checkout_dir = scripts_dir.parent if scripts_dir.name == "mutants" else scripts_dir
    return scripts_dir / filename, checkout_dir / filename


def check_document(spec, script, path, content):
    path.write_text(content, encoding="utf-8")
    assert spec is not None and spec.loader is not None
    checker = importlib.util.module_from_spec(spec)
    checker.__file__ = str(script)
    spec.loader.exec_module(checker)
    args = [str(path)]
    with redirect_stdout(io.StringIO()) as stdout, redirect_stderr(io.StringIO()) as stderr:
        status = checker.main(args)
    return subprocess.CompletedProcess(args, status, stdout.getvalue(), stderr.getvalue())
