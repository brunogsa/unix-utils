"""Prove the files Codex and the agents read name this
repo's paths, not Claude Code's `~/.claude/scripts/` or
`~/.claude/hooks/`.

Those two folders are symlinks that only exist after Claude
Code's install step ran, so a reference through them breaks
on a machine that runs Codex alone.

`settings.json` is exempt: it is Claude Code's own config, and
Claude resolves its commands through those links.

Usage:
  ./run-tests.py <this file>
"""
import ast
import re
import unittest
from pathlib import Path

AGENTS_CLI_DIR = Path(__file__).resolve().parents[2]

CLAUDE_HOME_REFERENCE = re.compile(r"~/\.claude/(scripts|hooks)/")
CLAUDE_HOME_LINKED_FOLDERS = {"scripts", "hooks"}

# Codex's hook registrations, every agent prompt, every skill
# and the shared instructions are what an AI or Codex follows.
CHECKED_GLOBS = [
    "codex/hooks.json",
    "AGENTS.md",
    "agents/*.md",
    "skills/**/*.md",

    # Hook text an AI reads back: a block message and a
    # docstring.
    "hooks/check-spec-and-plan-coverage.py",
    "hooks/check-agent-contracts-before-stop.py",
    "hooks/tests/check-spec-and-plan-coverage.test.py",
]


# tdd-green-coder.md and tdd-red-verifier.md name the
# home-linked path on purpose: the commit-evidence hook trusts
# only a capture script reached through ~/.claude/scripts.
#
# Their frontmatter hooks also run through ~/.claude/hooks.
EXEMPT_FILES = {"agents/tdd-green-coder.md", "agents/tdd-red-verifier.md"}


def _checked_files():
    for pattern in CHECKED_GLOBS:
        for path in AGENTS_CLI_DIR.glob(pattern):
            if path.relative_to(AGENTS_CLI_DIR).as_posix() not in EXEMPT_FILES:
                yield path


def _get_path_operands(node):
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        return _get_path_operands(node.left) + [node.right]
    return [node]


def _get_slash_or_call_path_part_lists(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            yield _get_path_operands(node)
        elif isinstance(node, ast.Call):
            yield node.args


def _get_split_claude_home_lines(source):
    lines = []
    for parts in _get_slash_or_call_path_part_lists(ast.parse(source)):
        values = [part.value if isinstance(part, ast.Constant) else None for part in parts]
        for first, second, part in zip(values, values[1:], parts):
            if first == ".claude" and second in CLAUDE_HOME_LINKED_FOLDERS:
                lines.append(part.lineno)
    return sorted(set(lines))


def _python_sources():
    for path in sorted(AGENTS_CLI_DIR.rglob("*.py")):
        relative_parts = path.relative_to(AGENTS_CLI_DIR).parts
        if "tests" not in relative_parts and "node_modules" not in relative_parts:
            yield path


class TestNoSplitClaudeHomePaths(unittest.TestCase):
    def test_should_build_no_claude_home_scripts_or_hooks_path_from_separate_literals(self):
        offenders = [
            f"{path.relative_to(AGENTS_CLI_DIR)}:{line}"
            for path in _python_sources()
            for line in _get_split_claude_home_lines(path.read_text(encoding="utf-8"))
        ]

        self.assertEqual(
            offenders, [],
            msg='resolve it beside the file: Path(__file__).resolve().parent.parent / "scripts"')

    def test_should_flag_a_claude_home_scripts_path_joined_by_slash_or_by_os_path_join(self):
        source = (
            'a = Path.home() / ".claude" / "scripts" / "check-spec-and-plan.py"\n'
            'b = os.path.join(os.path.expanduser("~"), ".claude", "hooks", NAME)\n'
        )

        self.assertEqual(_get_split_claude_home_lines(source), [1, 2])

    def test_should_allow_a_claude_home_path_outside_the_linked_folders(self):
        source = 'a = Path.home() / ".claude" / "settings.json"\nb = os.path.join(root, ".claude", "skills")\n'

        self.assertEqual(_get_split_claude_home_lines(source), [])


class TestNoClaudeHomeReferences(unittest.TestCase):
    def test_should_find_the_files_it_checks(self):
        self.assertGreater(len(list(_checked_files())), 50)

    def test_should_name_no_claude_home_scripts_or_hooks_path_in_codex_or_agent_files(self):
        offenders = []
        for path in _checked_files():
            for number, line in enumerate(path.read_text().splitlines(), 1):
                if CLAUDE_HOME_REFERENCE.search(line):
                    offenders.append(f"{path.relative_to(AGENTS_CLI_DIR)}:{number}")

        self.assertEqual(
            offenders, [],
            msg="use ~/unix-utils/configs/ai-docs/agents-cli/<scripts|hooks>/ instead")

    def test_should_flag_a_claude_home_path_in_a_sample_line(self):
        self.assertIsNotNone(
            CLAUDE_HOME_REFERENCE.search("run ~/.claude/hooks/x.sh"))
        self.assertIsNone(
            CLAUDE_HOME_REFERENCE.search("run ~/unix-utils/configs/ai-docs/agents-cli/hooks/x.sh"))


if __name__ == "__main__":
    unittest.main()
