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


def _read_help_example():
    example = re.search(r"^```python\n(.*?)^```$", _read_scripts_section(), re.MULTILINE | re.DOTALL)
    if example is None:
        raise AssertionError("the Scripts section must include a Python help example")
    return example.group(1)


class TestCodeStandardsScriptsSectionHappy(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
