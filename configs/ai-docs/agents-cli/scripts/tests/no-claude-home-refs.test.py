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
import re
import unittest
from pathlib import Path

AGENTS_CLI_DIR = Path(__file__).resolve().parents[2]

CLAUDE_HOME_REFERENCE = re.compile(r"~/\.claude/(scripts|hooks)/")

# Codex's hook registrations, every agent prompt, every skill
# and the shared instructions are what an AI or Codex follows.
CHECKED_GLOBS = [
    "codex/hooks.json",
    "AGENTS.md",
    "agents/*.md",
    "skills/**/*.md",
    # Hook text an AI reads back: a block message and a docstring.
    "hooks/check-spec-and-plan-coverage.py",
    "hooks/check-agent-contracts-before-stop.py",
    "hooks/tests/check-spec-and-plan-coverage.test.py",
]


# tdd-coder.md and tdd-red-verifier.md name the home-linked
# path on purpose: the commit-evidence hook trusts only a
# capture script reached through ~/.claude/scripts.
#
# Their frontmatter hooks also run through ~/.claude/hooks.
EXEMPT_FILES = {"agents/tdd-coder.md", "agents/tdd-red-verifier.md"}


def _checked_files():
    for pattern in CHECKED_GLOBS:
        for path in AGENTS_CLI_DIR.glob(pattern):
            if path.relative_to(AGENTS_CLI_DIR).as_posix() not in EXEMPT_FILES:
                yield path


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
