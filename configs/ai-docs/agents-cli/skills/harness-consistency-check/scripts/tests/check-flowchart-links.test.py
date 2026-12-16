import os
import subprocess
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables


CHECKER = Path(__file__).resolve().parents[1] / "check-flowchart-links.py"
SKILLS_TREE = Path(__file__).resolve().parents[3]
POINTER = "](assets/flowchart.md)"
LINKED_BODY = f"See [flowchart]{POINTER}."
UNLINKED_BODY = "Do the thing."
FLOWCHART = "flowchart TD\n  start --> finish\n"
USAGE = (
    "check-flowchart-links.py - Verify every skill flowchart\n"
    "and its SKILL.md pointer reference each other.\n"
    "\n"
    "Usage:\n"
    "  check-flowchart-links.py <skills-dir>\n"
    "\n"
    "stdout: one line per skill whose link is one-directional\n"
    "exit: 0 all bidirectional, 1 broken, 2 bad input\n"
)


@pytest.fixture
def private_env(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    return with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(home), "LC_ALL": "C"})


@pytest.fixture
def run_checker(private_env):
    def run(*args):
        return subprocess.run(
            [str(CHECKER), *map(str, args)],
            env=private_env,
            capture_output=True,
            text=True,
            check=False,
            timeout=30,
        )

    return run


def write_skill(root, name, body, with_flowchart):
    skill = root / name
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(f"---\nname: {name}\n---\n\n{body}\n")
    if with_flowchart:
        (skill / "assets").mkdir()
        (skill / "assets" / "flowchart.md").write_text(FLOWCHART)


@pytest.fixture
def skills_root(tmp_path):
    root = tmp_path / "skills"
    write_skill(root, "well-linked-skill", LINKED_BODY, with_flowchart=True)
    return root


def outcome(result):
    return result.returncode, result.stdout, result.stderr


class TestLinkDirections:
    def test_live_skills_tree_links_every_flowchart_both_ways(self, run_checker):
        result = run_checker(SKILLS_TREE)

        assert result.returncode == 0, result.stdout + result.stderr

    def test_flags_a_flowchart_its_skill_md_never_points_at(self, run_checker, skills_root):
        write_skill(skills_root, "orphan-flowchart-skill", UNLINKED_BODY, with_flowchart=True)

        assert outcome(run_checker(skills_root)) == (
            1,
            "orphan-flowchart-skill: assets/flowchart.md exists, SKILL.md does not link it\n",
            "",
        )

    def test_flags_a_skill_md_pointing_at_a_missing_flowchart(self, run_checker, skills_root):
        write_skill(skills_root, "dangling-pointer-skill", LINKED_BODY, with_flowchart=False)

        assert outcome(run_checker(skills_root)) == (
            1,
            "dangling-pointer-skill: SKILL.md links assets/flowchart.md, file is missing\n",
            "",
        )

    def test_skips_broken_skill_folders_git_ignores(self, run_checker, skills_root, private_env):
        write_skill(skills_root, "ignored-orphan", UNLINKED_BODY, with_flowchart=True)
        write_skill(skills_root, "ignored-dangling", LINKED_BODY, with_flowchart=False)
        (skills_root / ".gitignore").write_text("ignored-orphan/\nignored-dangling/\n")
        subprocess.run(
            ["git", "-C", str(skills_root), "init", "-q"],
            env=private_env,
            check=True,
            timeout=30,
        )

        assert outcome(run_checker(skills_root)) == (0, "", "")


class TestCommandLine:
    @pytest.mark.parametrize("flag", ["--help", "-h"])
    def test_prints_usage_on_stdout_for_a_help_flag(self, run_checker, flag):
        assert outcome(run_checker(flag)) == (0, USAGE, "")

    @pytest.mark.parametrize(
        "args",
        [pytest.param((), id="no-directory"), pytest.param(("a", "b"), id="two-directories")],
    )
    def test_refuses_any_count_but_one_skills_directory(self, run_checker, args):
        assert outcome(run_checker(*args)) == (
            2,
            "",
            "ERROR: expected exactly one skills directory\n" + USAGE,
        )

    def test_refuses_a_skills_path_that_is_not_a_directory(self, run_checker, tmp_path):
        missing = tmp_path / "no-such-skills"

        assert outcome(run_checker(missing)) == (2, "", f"ERROR: not a directory: {missing}\n")
