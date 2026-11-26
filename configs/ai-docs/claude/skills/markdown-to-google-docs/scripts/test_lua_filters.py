#!/usr/bin/env python3
# test_lua_filters.py: runs the real pandoc with each Lua filter
# in ../assets and checks where the custom-style Divs land.
#
# Needs the pandoc binary; a missing one fails every test.
#
# Usage:
#   python3 test_lua_filters.py
#   pytest test_lua_filters.py
#
# stdout: unittest results
# exit: 0 when every test passes, 1 otherwise
import re
import subprocess
import unittest
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "assets"
LIST_END = ASSETS / "listend.lua"
TABLE_CELL = ASSETS / "tablecell.lua"


def native(markdown, lua_filter):
    """Pandoc's native AST for markdown, through one filter."""
    result = subprocess.run(
        ["pandoc", "-f", "markdown", "-t", "native",
         "--lua-filter", str(lua_filter)],
        input=markdown, capture_output=True, text=True, check=True)
    return result.stdout


def styled_para(style, text):
    """Regex for a Para of text directly inside a style Div."""
    return (r'custom-style" , "%s" \) \] \)\s+\[ Para \[ Str "%s" \] \]'
            % (style, text))


class ListEndTest(unittest.TestCase):
    def test_tags_the_last_paragraph_of_a_loose_item(self):
        output = native("- a\n\n- b\n", LIST_END)

        self.assertRegex(output, styled_para("List End", "a"))
        self.assertRegex(output, styled_para("List End", "b"))

    def test_turns_the_plain_of_a_tight_item_into_a_tagged_para(self):
        output = native("- x\n- y\n", LIST_END)

        self.assertRegex(output, styled_para("List End", "y"))
        self.assertNotIn('Plain [ Str "y" ]', output)

    def test_tags_the_last_paragraph_of_the_sub_bullets_not_the_item_text(self):
        output = native("- a\n  - sub\n\n- b\n", LIST_END)

        self.assertIn('Plain [ Str "a" ]', output)
        self.assertRegex(output, styled_para("List End", "sub"))

    def test_leaves_a_list_nested_in_a_quote_untagged(self):
        output = native("> - a\n> - b\n", LIST_END)

        self.assertNotIn("List End", output)


class TableCellTest(unittest.TestCase):
    TABLE = "| head |\n|------|\n| body |\n"

    def test_wraps_the_header_cell_in_a_table_text_div(self):
        output = native(self.TABLE, TABLE_CELL)

        self.assertRegex(output, styled_para("Table Text", "head"))

    def test_wraps_the_body_cell_in_a_table_text_div(self):
        output = native(self.TABLE, TABLE_CELL)

        self.assertRegex(output, styled_para("Table Text", "body"))

    def test_leaves_no_plain_in_a_cell(self):
        output = native(self.TABLE, TABLE_CELL)

        self.assertNotIn("Plain", output)


class UntaggedDocumentTest(unittest.TestCase):
    def test_list_end_filter_leaves_a_table_alone(self):
        self.assertNotIn("Table Text", native(TableCellTest.TABLE, LIST_END))

    def test_table_cell_filter_leaves_a_list_alone(self):
        self.assertNotIn("List End", native("- a\n- b\n", TABLE_CELL))


if __name__ == "__main__":
    unittest.main()
