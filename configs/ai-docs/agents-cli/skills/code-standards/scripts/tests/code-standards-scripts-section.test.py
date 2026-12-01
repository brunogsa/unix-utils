import ast
import re
import subprocess
import sys
import tokenize
import unittest
from io import StringIO
from pathlib import Path

# unix-utils repo root: this test file's own checkout,
# seven levels above scripts/tests/.
UNIX_UTILS_ROOT = Path(__file__).resolve().parents[7]
SKILL_MD = (
    UNIX_UTILS_ROOT
    / "configs/ai-docs/agents-cli/skills/code-standards/SKILL.md"
)
SCRIPT_AUTHORING_MD = (
    SKILL_MD.parent / "references/script-authoring.md"
)

# The pre-rewrite language-rule sentence this task deletes;
# it must not survive in the rewritten section.
OLD_CONTRADICTORY_RULE = "Bash for linear/glue, Node.js for structured data"


def _read_scripts_section():
    """Return the `## Scripts` section's raw text, from its own
    heading up to (not including) the next top-level `## `
    heading, or end of file if `## Scripts` is the last
    section."""
    text = SKILL_MD.read_text()
    match = re.search(r"^## Scripts$", text, re.MULTILINE)
    if match is None:
        raise AssertionError("SKILL.md has no '## Scripts' heading")
    start = match.end()
    next_heading = re.search(r"^## ", text[start:], re.MULTILINE)
    end = start + next_heading.start() if next_heading else len(text)
    return text[start:end]


def _find_unix_philosophy_instruction_lines(text):
    """Return every '- [Instruction]' bullet line in `text` that
    mentions the Unix philosophy.

    Takes raw text rather than reading SKILL_MD itself, so the
    same AC-32 counting rule can run against the whole file and
    against an inline fixture - the fixture is what proves the
    rule actually counts file-wide, not just within one section.
    """
    return [
        line for line in text.splitlines()
        if line.strip().startswith("- [Instruction]")
        and "Unix philosophy" in line
    ]


def _read_help_example():
    example = re.search(r"^```python\n(.*?)^```$", _read_scripts_section(), re.MULTILINE | re.DOTALL)
    if example is None:
        raise AssertionError("the Scripts section must include a Python help example")
    return example.group(1)


class TestCodeStandardsScriptsSectionHappy(unittest.TestCase):
    def test_should_carry_exactly_one_unix_philosophy_instruction_in_the_whole_file(self):
        whole_file_text = SKILL_MD.read_text()

        instruction_lines_with_unix_philosophy = (
            _find_unix_philosophy_instruction_lines(whole_file_text))

        self.assertEqual(
            len(instruction_lines_with_unix_philosophy), 1,
            msg="expected exactly one [Instruction] bullet mentioning "
                "'Unix philosophy' in the whole SKILL.md, found: "
                f"{instruction_lines_with_unix_philosophy}")

    def test_should_print_the_usage_contract_to_stdout_and_exit_successfully_on_help(self):
        result = subprocess.run(
            [sys.executable, "-c", _read_help_example(), "--help"],
            capture_output=True,
            text=True,
            check=False,
            stdin=subprocess.DEVNULL,
            timeout=10,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertEqual(
            result.stdout,
            "extract-field.py - Extract a field from JSON lines\n\n"
            "Usage:\n"
            "  extract-field.py <field> [file]\n"
            "  cat data.jsonl | extract-field.py .name\n\n"
            "stdin: JSON lines, when no file argument is given\n"
            "stdout: the extracted field value, one per line\n"
            "exit: 0 on success, 1 on bad input\n",
        )

    def test_should_keep_usage_help_out_of_source_comments_and_docstrings(self):
        source = _read_help_example()
        comments = [
            token.string for token in tokenize.generate_tokens(StringIO(source).readline)
            if token.type == tokenize.COMMENT
        ]
        docstrings = [
            ast.get_docstring(node) or "" for node in ast.walk(ast.parse(source))
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        ]

        self.assertNotRegex("\n".join(comments + docstrings), r"(?im)^\s*(?:#\s*)?usage:")

    def test_should_state_the_python_default_language_rule_with_no_surviving_bash_or_node_contradiction(self):
        self.assertNotIn(
            OLD_CONTRADICTORY_RULE, _read_scripts_section(),
            msg="the old 'Bash for linear/glue, Node.js for structured "
                "data' rule must not survive the rewrite")

        # The language rule lives in the script-authoring
        # reference the Scripts section points at, keeping
        # SKILL.md under its instruction budget.
        section = SCRIPT_AUTHORING_MD.read_text()

        self.assertNotIn(
            OLD_CONTRADICTORY_RULE, section,
            msg="the old 'Bash for linear/glue, Node.js for structured "
                "data' rule must not survive the rewrite")

        self.assertRegex(
            section, r"[Dd]efault\b.*\bPython\b",
            msg="section must state Python as the default target "
                "language")

        self.assertIn(
            "# Requires-npm: <package> - <stdlib gap>", section,
            msg="section must state the exact "
                "'# Requires-npm: <package> - <stdlib gap>' header "
                "line convention for the .js exception")

        self.assertRegex(
            section, r"stdlib\s+cannot",
            msg="section must require the Requires-npm line to name "
                "a gap Python's stdlib cannot cover")


class TestCodeStandardsScriptsSectionGuardHelpers(unittest.TestCase):
    def test_should_report_a_second_unix_philosophy_instruction_found_outside_the_scripts_section(self):
        fixture_text = (
            "## Scripts\n"
            "\n"
            "- [Instruction] **CRITICAL: Follow the Unix "
            "philosophy - make each script do one thing well.**\n"
            "\n"
            "## Naming\n"
            "\n"
            "- [Instruction] **CRITICAL: Follow the Unix "
            "philosophy - name things by purpose.**\n"
        )

        instruction_lines_with_unix_philosophy = (
            _find_unix_philosophy_instruction_lines(fixture_text))

        self.assertEqual(
            len(instruction_lines_with_unix_philosophy), 2,
            msg="a whole-file guard must count both the "
                "'## Scripts' instruction and the duplicate added "
                "in a different section, not stop at the first one "
                f"found: {instruction_lines_with_unix_philosophy}")


if __name__ == "__main__":
    unittest.main()
