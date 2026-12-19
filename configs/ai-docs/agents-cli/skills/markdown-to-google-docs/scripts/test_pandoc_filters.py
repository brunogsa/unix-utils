#!/usr/bin/env python3
import copy
import importlib
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
listend = importlib.import_module("listend")
tablebullets = importlib.import_module("tablebullets")


def pandoc(text, source_format, output_format, *extra):
    return subprocess.run(
        ["pandoc", "-f", source_format, "-t", output_format, *extra],
        input=text, capture_output=True, text=True, check=True).stdout


def filtered_json(markdown, filter_main):
    document = pandoc(markdown, "markdown", "json")
    output = io.StringIO()
    with patch.object(sys, "stdin", io.StringIO(document)), patch.object(sys, "stdout", output):
        filter_main()
    return output.getvalue()


def filtered_native(markdown, filter_main):
    return pandoc(filtered_json(markdown, filter_main), "json", "native")


def styled_para(style, text):
    """Regex for a Para of text directly inside a style Div."""
    return (r'custom-style" , "%s" \) \] \)\s+\[ Para \[ Str "%s" \] \]'
            % (style, text))


class ListEndTest(unittest.TestCase):
    def test_tags_the_last_paragraph_of_a_loose_item(self):
        output = pandoc("- a\n\n- b\n", "markdown", "native", "--filter", str(SCRIPTS / "listend.py"))

        self.assertRegex(output, styled_para("List End", "a"))
        self.assertRegex(output, styled_para("List End", "b"))

    def test_wraps_each_loose_item_paragraph_in_a_style_without_an_identifier(self):
        document = json.loads(filtered_json("- alpha\n\n- beta\n", listend.main))
        expected_items = [
            [{"t": "Div", "c": [
                ["", [], [["custom-style", "List End"]]],
                [{"t": "Para", "c": [{"t": "Str", "c": label}]}],
            ]}]
            for label in ("alpha", "beta")
        ]
        self.assertEqual(document["blocks"], [{"t": "BulletList", "c": expected_items}])

    def test_turns_the_plain_of_a_tight_item_into_a_tagged_para(self):
        output = filtered_native("- x\n- y\n", listend.main)

        self.assertRegex(output, styled_para("List End", "y"))
        self.assertNotIn('Plain [ Str "y" ]', output)

    def test_tags_the_last_paragraph_of_the_sub_bullets_not_the_item_text(self):
        output = filtered_native("- a\n  - sub\n\n- b\n", listend.main)

        self.assertIn('Plain [ Str "a" ]', output)
        self.assertRegex(output, styled_para("List End", "sub"))

    def test_leaves_a_list_nested_in_a_quote_untagged(self):
        output = filtered_native("> - a\n> - b\n", listend.main)

        self.assertNotIn("List End", output)

    def test_tags_the_final_item_of_a_nested_ordered_list(self):
        output = filtered_native("1. a\n   1. sub\n   2. final\n", listend.main)

        self.assertIn('Plain [ Str "sub" ]', output)
        self.assertRegex(output, styled_para("List End", "final"))


class TableBulletsTest(unittest.TestCase):
    """Each test compares the filtered table's AST with the AST
    of the bullets written out by hand."""

    UAT_HEADER = "| UAT | ERP | Prioridade |\n|---|---|---|\n"

    def assertBecomesBullets(self, table, bullets):
        actual = json.loads(filtered_json(table, tablebullets.main))
        expected = json.loads(pandoc(bullets, "markdown", "json"))
        self.assertEqual(actual["blocks"], expected["blocks"])

    def test_reuses_unchanged_ast_branches_without_mutating_the_document(self):
        markdown = (
            "---\ntitle: Orders\n---\n\n"
            "Untouched paragraph.\n\n"
            + self.UAT_HEADER + "| UAT-01 | SAS | Must |\n\n: Caption\n"
        )
        original = json.loads(pandoc(markdown, "markdown", "json"))
        no_tables = {**original, "blocks": original["blocks"][:1]}
        original_snapshot = copy.deepcopy(original)
        self.assertIs(tablebullets.replace_tables(no_tables), no_tables)
        filtered = tablebullets.replace_tables(original)
        self.assertEqual(original, original_snapshot)
        self.assertIs(filtered["meta"], original["meta"])
        self.assertIs(filtered["blocks"][0], original["blocks"][0])
        self.assertEqual(
            [block["t"] for block in filtered["blocks"]], ["Para", "Para", "BulletList"]
        )

    def test_turns_each_row_into_a_bullet_with_one_header_named_sub_bullet_per_other_column(self):
        self.assertBecomesBullets(
            self.UAT_HEADER
            + "| UAT-01 | SAS | Must |\n| UAT-02 | TOTVS | Should |\n",
            "- UAT-01\n  - ERP: SAS\n  - Prioridade: Must\n"
            "- UAT-02\n  - ERP: TOTVS\n  - Prioridade: Should\n")

    def test_skips_the_sub_bullet_of_an_empty_cell(self):
        self.assertBecomesBullets(
            self.UAT_HEADER + "| UAT-01 |  | Must |\n",
            "- UAT-01\n  - Prioridade: Must\n")

    def test_a_row_whose_other_cells_are_all_empty_gets_no_sub_bullets(self):
        self.assertBecomesBullets(
            self.UAT_HEADER + "| UAT-03 |  |  |\n",
            "- UAT-03\n")

    def test_a_table_with_no_body_rows_leaves_only_its_caption(self):
        self.assertBecomesBullets(
            self.UAT_HEADER + "\n: Casos de aceite\n",
            "Casos de aceite\n")

    def test_a_headerless_table_sub_bullet_is_just_the_cell_content(self):
        self.assertBecomesBullets(
            "-------  ------\nUAT-01   SAS\n-------  ------\n",
            "- UAT-01\n  - SAS\n")

    def test_keeps_code_bold_and_links_inside_cells(self):
        output = pandoc(
            "| UAT | ERP | Pedido |\n|---|---|---|\n"
            "| **UAT-01** | `SAS` | [Pedido 4512](https://example.com/pedidos/4512) |\n",
            "markdown", "native", "--filter", str(SCRIPTS / "tablebullets.py"),
        )
        bullets = (
            "- **UAT-01**\n  - ERP: `SAS`\n"
            "  - Pedido: [Pedido 4512](https://example.com/pedidos/4512)\n"
        )

        self.assertEqual(output, pandoc(bullets, "markdown", "native"))

    def test_strips_formatting_from_a_multiword_header_label(self):
        self.assertBecomesBullets(
            "| UAT | **Order** `status` [details](https://example.com) |\n"
            "|---|---|\n"
            "| UAT-01 | Ready |\n",
            "- UAT-01\n  - Order status details: Ready\n")

    def assertHeaderBecomesLabel(self, header, label_words):
        document = json.loads(pandoc(
            "| UAT | Label |\n|---|---|\n| UAT-01 | Ready |\n", "markdown", "json"))
        header_blocks = json.loads(pandoc(header, "markdown", "json"))["blocks"]
        table = document["blocks"][0]
        _, _, _, (_, header_rows), _, _ = table["c"]
        _, header_cells = header_rows[0]
        header_cells[1][4] = header_blocks

        actual = tablebullets.replace_tables(document)
        expected = json.loads(pandoc("- UAT-01\n  - Ready\n", "markdown", "json"))
        expected_cell = expected["blocks"][0]["c"][0][1]["c"][0][0]
        prefix = []
        for word in label_words:
            prefix.extend([{"t": "Str", "c": word}, {"t": "Space"}])
        expected_cell["c"] = prefix + expected_cell["c"]
        self.assertEqual(actual["blocks"], expected["blocks"])

    def test_preserves_formula_text_in_the_header_label(self):
        self.assertHeaderBecomesLabel("$x$", ["x:"])

    def test_separates_header_words_across_soft_hard_or_html_breaks(self):
        for header in ("Order\nstatus", "Order  \nstatus", "Order<br>status"):
            with self.subTest(header=header):
                self.assertHeaderBecomesLabel(header, ["Order", "status:"])

    def test_omits_raw_html_comments_from_the_header_label(self):
        self.assertHeaderBecomesLabel("Order<!--internal note-->Status", ["OrderStatus:"])

    def test_omits_footnote_text_from_the_header_label(self):
        self.assertHeaderBecomesLabel("Order[^note]Status\n\n[^note]: Internal note.", ["OrderStatus:"])

    def test_preserves_displayed_citation_text_in_the_header_label(self):
        self.assertHeaderBecomesLabel("[@order]", ["[@order]:"])

    def test_preserves_typographic_quotes_in_the_header_label(self):
        self.assertHeaderBecomesLabel('"Order"', ["“Order”:"])

    def test_strips_leading_breaks_from_the_header_label(self):
        self.assertHeaderBecomesLabel("<br>Order", ["Order:"])

    def test_preserves_leading_nonbreaking_space_in_the_header_label(self):
        self.assertHeaderBecomesLabel(r"\ Order", ["\u00a0Order:"])

    def test_preserves_initial_letters_in_the_header_label(self):
        self.assertHeaderBecomesLabel("XML", ["XML:"])

    def test_turns_the_caption_into_a_paragraph_before_the_list(self):
        self.assertBecomesBullets(
            self.UAT_HEADER + "| UAT-01 | SAS | Must |\n\n: Casos de aceite\n",
            "Casos de aceite\n\n- UAT-01\n  - ERP: SAS\n  - Prioridade: Must\n")

    def test_keeps_every_paragraph_of_a_multi_paragraph_cell(self):
        self.assertBecomesBullets(
            "+--------+-------------------+\n"
            "| UAT    | Passos            |\n"
            "+========+===================+\n"
            "| UAT-01 | Abrir o pedido.   |\n"
            "|        |                   |\n"
            "|        | Conferir o CNPJ.  |\n"
            "+--------+-------------------+\n",
            "- UAT-01\n  - Passos: Abrir o pedido.\n\n    Conferir o CNPJ.\n")

    def test_fails_the_build_on_a_table_with_a_merged_cell(self):
        merged = (
            "+-----+-----+-----+\n"
            "| A   | B   | C   |\n"
            "+=====+=====+=====+\n"
            "| a1  | b1  | c1  |\n"
            "+-----+-----+-----+\n"
            "| a2  | b2  | c2  |\n"
            "+     +-----+-----+\n"
            "|     | b3  | c3  |\n"
            "+-----+-----+-----+\n")

        with self.assertRaises(SystemExit) as raised:
            filtered_json(merged, tablebullets.main)

        message = " ".join(str(raised.exception.code).lower().split())
        self.assertRegex(message, r"\ba table has merged cells; split them\b")
        self.assertRegex(message, r"\bcell becomes one labelled bullet\b")

    def test_rejects_a_cell_spanning_two_columns(self):
        merged = (
            "+-----+-----+\n"
            "| A   | B   |\n"
            "+=====+=====+\n"
            "| merged    |\n"
            "+-----------+\n"
        )
        with self.assertRaises(SystemExit) as raised:
            filtered_json(merged, tablebullets.main)

        self.assertIn("merged cells", str(raised.exception.code))

    def test_keeps_the_paragraph_after_a_table(self):
        self.assertBecomesBullets(
            self.UAT_HEADER + "| UAT-01 | SAS | Must |\n\nNext steps.\n",
            "- UAT-01\n  - ERP: SAS\n  - Prioridade: Must\n\nNext steps.\n")

    def test_puts_the_label_on_its_own_line_when_a_cell_starts_with_a_list(self):
        output = filtered_native(
            "+-----+--------+\n"
            "| UAT | Passos |\n"
            "+=====+========+\n"
            "| U-1 | - a    |\n"
            "|     | - b    |\n"
            "+-----+--------+\n",
            tablebullets.main)

        self.assertRegex(
            output,
            r'Plain \[ Str "Passos:" , Space \]\s+, BulletList\s+'
            r'\[ \[ Plain \[ Str "a" \] \] , \[ Plain \[ Str "b" \] \] \]')


if __name__ == "__main__":
    unittest.main()
