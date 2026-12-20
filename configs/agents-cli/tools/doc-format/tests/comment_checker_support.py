import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace

import pytest

from document_checker_support import empty_repo_template


SCRIPT = os.environ.get("CHECK_COMMENT_FORMAT_SCRIPT") or str(
    Path(__file__).resolve().parents[1] / "check-comment-format.py"
)
INTERPRETER = os.environ.get("CHECK_COMMENT_FORMAT_INTERPRETER") or (
    sys.executable if SCRIPT.endswith(".py") else "node"
)
SHEBANG = "#!/usr/bin/env python3"
AGGREGATOR = (
    "The aggregator collapses the many records one response "
    "emits into a single billed unit."
)


def lines(*rows):
    return "\n".join(rows) + "\n"


def read(file):
    return file.read_bytes().decode()


def git(directory, *args):
    subprocess.run(
        ["git", "-C", directory, *args],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env={**os.environ, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull},
        check=True,
        timeout=10,
    )


def commit_all(repo):
    git(repo, "add", "-A")
    git(
        repo, "-c", "user.email=test@example.com", "-c", "user.name=test",
        "-c", "maintenance.auto=false", "commit", "-q", "-m", "base",
    )


def initialize_repo(repo):
    git(repo, "init", "-q", "--template=", ".")


@lru_cache(maxsize=None)
def committed_repo_template(root, file, before):
    directory = Path(tempfile.mkdtemp(prefix="committed-comment-repo-", dir=root))
    repo = directory / "repo"
    shutil.copytree(empty_repo_template(root, initialize_repo), repo, symlinks=True)
    target = repo / file
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(before.encode())
    commit_all(repo)
    return repo


def comment_words(file):
    prefix = re.compile(r"^(\*/|/\*\*|/\*|\*|//|#)\s?")
    words = []
    for line in read(file).split("\n"):
        stripped = line.strip()
        if prefix.match(stripped):
            words.extend(prefix.sub("", stripped).split())
    return "\n".join(words)


def over_cap(file):
    return "\n".join(line for line in read(file).split("\n") if len(line) > 64)


def without_headers(output):
    return "\n".join(line for line in output.split("\n") if not line.startswith("=="))


class CommentChecker:
    def __init__(self, directory):
        self.directory = directory

    def put(self, name, contents):
        file = self.directory / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(contents.encode())
        return file

    def run(self, args, cwd=None, *, combine_output=True):
        if (
            os.environ.get("CHECK_COMMENT_FORMAT_SCRIPT")
            or os.environ.get("CHECK_COMMENT_FORMAT_INTERPRETER")
        ):
            return self.run_external(args, cwd, combine_output=combine_output)
        stdout = io.TextIOWrapper(io.BytesIO(), encoding="utf-8", write_through=True)
        stderr = stdout if combine_output else io.TextIOWrapper(
            io.BytesIO(), encoding="utf-8", write_through=True
        )
        with pytest.MonkeyPatch.context() as patch:
            patch.chdir(cwd or self.directory)
            patch.syspath_prepend(str(Path(SCRIPT).parent))
            patch.setattr(sys, "stdin", io.StringIO())
            from comment_format.cli import main

            with redirect_stdout(stdout), redirect_stderr(stderr):
                status = main([str(arg) for arg in args])
        output = stdout.buffer.getvalue().decode("utf-8")
        return SimpleNamespace(
            status=status,
            out=output.rstrip("\n"),
            stderr=None if combine_output else stderr.buffer.getvalue().decode("utf-8"),
            stdout=output,
        )

    def run_external(self, args, cwd=None, *, combine_output=True):
        result = subprocess.run(
            [INTERPRETER, SCRIPT, *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT if combine_output else subprocess.PIPE,
            cwd=cwd or self.directory,
            encoding="utf-8",
            timeout=10,
        )
        return SimpleNamespace(
            status=result.returncode,
            out=result.stdout.rstrip("\n"),
            stderr=result.stderr,
            stdout=result.stdout,
        )

    def fix(self, file):
        return self.run(["--fix", file])

    def check(self, file):
        return self.run([file])

    def loss_of(self, file):
        return self.run(["--content-loss", file])

    def new_repo(self, name):
        repo = self.directory / name
        shutil.copytree(
            empty_repo_template(self.directory.parent, initialize_repo), repo, symlinks=True
        )
        return repo

    def committed(self, name, file, before, after=None):
        repo = self.directory / name
        shutil.copytree(
            committed_repo_template(self.directory.parent, file, before), repo, symlinks=True
        )
        target = repo / file
        if after is not None:
            target.write_bytes(after.encode())
        return SimpleNamespace(repo=repo, file=target)


@pytest.fixture
def checker(tmp_path):
    return CommentChecker(tmp_path)
