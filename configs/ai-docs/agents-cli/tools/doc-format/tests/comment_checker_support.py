import os
import re
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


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
    git(repo, "commit", "-q", "-m", "base")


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
        repo.mkdir()
        git(repo, "init", "-q", ".")
        git(repo, "config", "user.email", "test@example.com")
        git(repo, "config", "user.name", "test")
        return repo

    def committed(self, name, file, before, after=None):
        repo = self.new_repo(name)
        target = self.put(Path(name) / file, before)
        commit_all(repo)
        if after is not None:
            target.write_bytes(after.encode())
        return SimpleNamespace(repo=repo, file=target)


@pytest.fixture
def checker(tmp_path):
    return CommentChecker(tmp_path)
