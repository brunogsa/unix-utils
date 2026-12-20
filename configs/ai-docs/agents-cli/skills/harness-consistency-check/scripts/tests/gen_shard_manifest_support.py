"""Fixture builders the gen-shard-manifest suites share.

Named without a `.test.py` or `test_` marker, so pytest
imports it and never collects it.
"""

import importlib
import os
import subprocess
import sys
from pathlib import Path

from child_process_env import with_coverage_collector_variables

SCRIPT = Path(__file__).resolve().parent.parent / "gen-shard-manifest.py"
sys.path.insert(0, str(SCRIPT.parents[3] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
CLAUDE_CONFIG = Path("configs") / "ai-docs" / "agents-cli"
SKILLS = CLAUDE_CONFIG / "skills"
SKILL_FRONTMATTER = '---\nname: {name}\ndescription: "Demo."\n---\n'


def new_fixture(tmp_path):
    repo = tmp_path / "repo"
    (repo / SKILLS).mkdir(parents=True)
    (repo / CLAUDE_CONFIG / "agents").mkdir()
    (repo / CLAUDE_CONFIG / "AGENTS.md").write_text("# Principles\n")
    return repo


def claude_root(repo):
    """The fixture's config dir spelled physically, since
    macOS's tmp dir sits behind a /private symlink."""
    return os.path.realpath(repo / CLAUDE_CONFIG)


def write_file(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def write_skill_file(repo, skill, relpath, text):
    write_file(repo / SKILLS / skill / relpath, text)


def write_skill(repo, skill, body):
    write_skill_file(repo, skill, "SKILL.md", SKILL_FRONTMATTER.format(name=skill) + body)


def write_synced_skill_file(repo, bucket, skill, text):
    write_file(repo / SKILLS / "synced" / bucket / skill / "SKILL.md", text)


def write_agent(repo, name):
    write_file(repo / CLAUDE_CONFIG / "agents" / f"{name}.md", f"# {name}\n")


def child_env(home):
    """An explicit allowlist, so the caller's git identity and
    config never reach the script or its git calls."""
    return with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(home), "LC_ALL": "C"})


def ignore_in_fixture(repo, home, ignored_lines):
    (repo / ".gitignore").write_text("".join(f"{line}\n" for line in ignored_lines))
    subprocess.run(
        ["git", "-C", str(repo), "init", "-q"], check=True, env=child_env(home),
    )


def run_gen(home, *args):
    home.mkdir(exist_ok=True)
    return run_python_cli(SCRIPT, *args, env=child_env(home))


def run_gen_process(home, *args):
    home.mkdir(exist_ok=True)
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
        env=child_env(home),
    )


def run_on_fixture(tmp_path, repo):
    return run_gen(tmp_path / "home", repo / CLAUDE_CONFIG)


def shard_files(output, slug):
    files = []
    in_shard = False
    for line in output.splitlines():
        if line == f"[SHARD] {slug}":
            in_shard = True
        elif in_shard and (line == "" or line.startswith("[SHARD] ")):
            return files
        elif in_shard:
            files.append(line)
    return files
