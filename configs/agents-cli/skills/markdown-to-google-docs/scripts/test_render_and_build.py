#!/usr/bin/env python3
# test_render_and_build.py: tests the image-ref rewrite and
# the .docx pandoc builds.
#
# Usage:
#   python3 test_render_and_build.py
#   pytest test_render_and_build.py
#
# stdout: unittest results
# exit: 0 when every test passes, 1 otherwise
import base64
import contextlib
import importlib.util
import io
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

# Load the script by path: pytest's importlib mode puts no
# scripts dir on sys.path, so a plain import fails there.
SCRIPT = Path(__file__).resolve().parent / "render_and_build.py"
_spec = importlib.util.spec_from_file_location("render_and_build", SCRIPT)
if _spec is None or _spec.loader is None:
    raise ImportError(f"cannot load {SCRIPT}")
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
rewrite_image_refs = _module.rewrite_image_refs
SCRIPTS = SCRIPT.parent
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
ASSETS = CHECKOUT_SCRIPTS.parent / "assets"

WIDTH_ATTR = "{width=6in}"
DIAGRAM_PNG = "/tmp/md2gdoc/doc/rendered/mermaid_01.png"
MARKDOWN = """# Doc

```mermaid
graph TD
  A --> B
```

![Logo](./x.png)

![Chart](./chart.png){width=3in}
"""


class RewriteImageRefsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.src_dir = Path(self.tmp.name).resolve()
        (self.src_dir / "x.png").write_bytes(b"png")
        (self.src_dir / "chart.png").write_bytes(b"png")
        self.output = rewrite_image_refs(
            text=MARKDOWN, rendered_pngs=[Path(DIAGRAM_PNG)],
            src_dir=self.src_dir, width_attr=WIDTH_ATTR)

    def tearDown(self):
        self.tmp.cleanup()

    def test_never_places_two_attribute_blocks_side_by_side(self):
        self.assertNotIn("}{", self.output)

    def test_mermaid_diagram_gets_one_page_width_attribute(self):
        self.assertIn(f"![Diagram 1]({DIAGRAM_PNG}){{width=6in}}\n", self.output)

    def test_relative_image_resolves_to_absolute_with_one_page_width_attribute(self):
        self.assertIn(f"![Logo]({self.src_dir / 'x.png'}){{width=6in}}\n", self.output)

    def test_image_with_its_own_width_keeps_it_instead_of_the_page_width(self):
        chart_refs = re.findall(r"!\[Chart\]\([^)]*\)\S*", self.output)
        self.assertEqual(len(chart_refs), 1)
        self.assertTrue(chart_refs[0].endswith(")" + "{width=3in}"), chart_refs[0])

    def test_relative_image_with_its_own_width_still_resolves_to_absolute(self):
        self.assertIn(f"![Chart]({self.src_dir / 'chart.png'}){{width=3in}}\n", self.output)

    def rewrite(self, text):
        return rewrite_image_refs(text=text, rendered_pngs=[],
                                  src_dir=self.src_dir, width_attr=WIDTH_ATTR)

    def test_image_syntax_inside_code_is_left_exactly_as_written(self):
        for code in ("Use `![Logo](x.png)` here.\n",
                     "Use `` ![Logo](x.png) `` here.\n",
                     "```\n![Logo](x.png)\n```\n"):
            with self.subTest(code=code):
                self.assertEqual(self.rewrite(code), code)

    def test_titled_relative_image_resolves_to_absolute_keeping_its_title(self):
        self.assertEqual(self.rewrite('![Logo](x.png "Marca")\n'),
                         f'![Logo]({self.src_dir / "x.png"} "Marca"){{width=6in}}\n')


# A valid 1x1 PNG, so pandoc embeds a real image instead of
# falling back to alt text.
ONE_PIXEL_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==")


class BuildDocxTest(unittest.TestCase):
    """Runs the whole script on a tiny markdown.

    It reads back the .docx that pandoc produced.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name).resolve()
        (self.dir / "x.png").write_bytes(ONE_PIXEL_PNG)

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, markdown):
        src = self.dir / "doc.md"
        src.write_text(markdown, encoding="utf-8")
        out_dir = self.dir / "out"
        run = subprocess.run(
            [sys.executable, str(CHECKOUT_SCRIPTS / SCRIPT.name), str(src), "--out-dir", str(out_dir)],
            capture_output=True, text=True,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.stderr = run.stderr
        return zipfile.ZipFile(out_dir / "doc.docx")

    def embedded_media(self, docx):
        return [name for name in docx.namelist() if name.startswith("word/media/")]

    def test_same_image_shown_twice_counts_as_one_embedded_image(self):
        self.build("![Logo](x.png)\n\nTexto.\n\n![Logo again](x.png)\n")
        self.assertIn("image refs: 1; embedded media in docx: 1", self.stderr)

    def test_image_syntax_inside_a_fenced_code_block_is_not_counted_as_an_image(self):
        for fence in ("```", "~~~"):
            with self.subTest(fence=fence):
                self.build(f"Exemplo:\n\n{fence}\n![x](nope.png)\n{fence}\n")
                self.assertIn("image refs: 0; embedded media in docx: 0", self.stderr)

    def test_image_syntax_inside_an_inline_code_span_is_not_counted_as_an_image(self):
        for span in ("`![x](nope.png)`", "`` ![x](nope.png) ``"):
            with self.subTest(span=span):
                self.build(f"Exemplo: {span} no texto.\n")
                self.assertIn("image refs: 0; embedded media in docx: 0", self.stderr)

    def test_titled_image_alone_embeds_its_image(self):
        docx = self.build('![Logo](x.png "Marca")\n')
        self.assertEqual(len(self.embedded_media(docx)), 1)

    def test_same_image_shown_with_and_without_a_title_counts_as_one_embedded_image(self):
        self.build('![Logo](x.png "Marca")\n\nTexto.\n\n![Logo again](x.png)\n')
        self.assertIn("image refs: 1; embedded media in docx: 1", self.stderr)

    def test_two_different_paths_to_identical_image_bytes_embed_two_images(self):
        (self.dir / "y.png").write_bytes(ONE_PIXEL_PNG)
        docx = self.build("![Logo](x.png)\n\nTexto.\n\n![Copy](y.png)\n")
        self.assertEqual(len(self.embedded_media(docx)), 2)
        self.assertIn("image refs: 2; embedded media in docx: 2", self.stderr)

    def test_keeps_angle_bracket_placeholder_text_outside_code(self):
        docx = self.build("| Campo | Data |\n|---|---|\n| inicio | **<data a definir>** |\n")
        self.assertIn("&lt;data a definir&gt;", docx.read("word/document.xml").decode())

    def test_image_alone_in_a_paragraph_gets_no_figure_or_caption_paragraph(self):
        docx = self.build("Texto antes.\n\n![Diagram 1](x.png)\n\nTexto depois.\n")
        document = docx.read("word/document.xml").decode()
        self.assertIn("<w:drawing>", document)
        self.assertNotIn("ImageCaption", document)
        self.assertNotIn("CaptionedFigure", document)

    def test_link_with_angle_bracket_destination_stays_a_hyperlink_to_that_url(self):
        docx = self.build("[t](<https://example.com/a b>)\n")
        self.assertIn("<w:hyperlink", docx.read("word/document.xml").decode())
        self.assertIn('Target="https://example.com/a%20b"',
                      docx.read("word/_rels/document.xml.rels").decode())

    UAT_TABLE = ("| UAT | ERP | Prioridade |\n|---|---|---|\n"
                 "| UAT-01 | SAS | Must |\n| UAT-02 | TOTVS | Should |\n")

    def paragraphs(self, docx):
        """Each docx body paragraph as (xml, its text)."""
        document = docx.read("word/document.xml").decode()
        paragraphs_xml = re.findall(r"<w:p>.*?</w:p>", document, re.S)
        return [(xml, "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml)))
                for xml in paragraphs_xml]

    def test_a_markdown_table_builds_a_docx_with_no_table(self):
        docx = self.build(self.UAT_TABLE)
        self.assertNotIn("<w:tbl>", docx.read("word/document.xml").decode())

    def test_the_last_sub_bullet_of_each_table_row_gets_the_list_end_gap(self):
        docx = self.build(self.UAT_TABLE)
        list_end_texts = [text for xml, text in self.paragraphs(docx)
                          if '<w:pStyle w:val="ListEnd" />' in xml]
        self.assertEqual(list_end_texts,
                         ["Prioridade: Must", "Prioridade: Should"])


class MainPipelineTest(unittest.TestCase):
    """Runs main() in-process with pandoc and unzip faked.

    The fake records every argv it receives.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name).resolve()
        self.src = self.dir / "doc.md"
        self.src.write_text("# Doc\n\nTexto sem imagens.\n", encoding="utf-8")
        self.out_dir = self.dir / "out"
        self.out_md = str(self.out_dir / "doc.pandoc.md")
        self.out_docx = str(self.out_dir / "doc.docx")
        self.calls = []

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, *extra_args, embedded_media=0):
        listing = "".join(f"  1234  word/media/image{i}.png\n"
                          for i in range(1, embedded_media + 1))

        def fake_run(argv, **_):
            self.calls.append(argv)
            stdout = listing if argv[0] == "unzip" else ""
            return subprocess.CompletedProcess(argv, 0, stdout=stdout, stderr="")

        argv = ["render_and_build.py", str(self.src), "--out-dir", str(self.out_dir), *extra_args]
        stdout = io.StringIO()
        with mock.patch.object(sys, "argv", argv), \
                mock.patch.object(_module, "BUNDLED_REFERENCE_DOC", ASSETS / "reference.docx"), \
                mock.patch.object(_module.subprocess, "run", side_effect=fake_run), \
                contextlib.redirect_stdout(stdout), \
                contextlib.redirect_stderr(io.StringIO()):
            _module.main()
        return stdout.getvalue()

    def pandoc_calls(self):
        return [argv for argv in self.calls if argv[0] == "pandoc"]

    def test_help_explains_how_custom_lua_filters_replace_the_bundled_filters(self):
        stdout = io.StringIO()
        with mock.patch.object(sys, "argv", [SCRIPT.name, "--help"]), \
                contextlib.redirect_stdout(stdout), self.assertRaises(SystemExit) as raised:
            _module.main()

        self.assertEqual(raised.exception.code, 0)
        help_text = " ".join(stdout.getvalue().lower().split())
        self.assertRegex(help_text, r"\bpandoc lua filter replacing the bundled python filters\b")
        self.assertRegex(help_text, r"\brepeat to run several in order\b")

    def test_runs_pandoc_once_with_the_bundled_house_style_when_no_style_flag_is_given(self):
        self.run_main()
        self.assertEqual(self.pandoc_calls(), [
            ["pandoc", "-f", "markdown-implicit_figures-raw_html",
             "--reference-doc", str(ASSETS / "reference.docx"),
             "--filter", str(SCRIPT.parent / "tablebullets.py"),
             "--filter", str(SCRIPT.parent / "listend.py"),
             self.out_md, "-o", self.out_docx]])

    def test_a_given_reference_doc_replaces_only_the_bundled_one_keeping_the_bundled_filters(self):
        reference_doc = self.dir / "house-style.docx"
        reference_doc.write_bytes(b"")
        self.run_main("--reference-doc", str(reference_doc))
        self.assertEqual(self.pandoc_calls(), [
            ["pandoc", "-f", "markdown-implicit_figures-raw_html",
             "--reference-doc", str(reference_doc),
             "--filter", str(SCRIPT.parent / "tablebullets.py"),
             "--filter", str(SCRIPT.parent / "listend.py"),
             self.out_md, "-o", self.out_docx]])

    def test_a_given_lua_filter_replaces_the_bundled_filters_keeping_the_bundled_reference_doc(self):
        callouts_filter = self.dir / "callouts.lua"
        callouts_filter.write_bytes(b"")
        self.run_main("--lua-filter", str(callouts_filter))
        self.assertEqual(self.pandoc_calls(), [
            ["pandoc", "-f", "markdown-implicit_figures-raw_html",
             "--reference-doc", str(ASSETS / "reference.docx"),
             "--lua-filter", str(callouts_filter),
             self.out_md, "-o", self.out_docx]])

    def test_prints_the_docx_path_as_the_only_stdout_line(self):
        stdout = self.run_main()
        self.assertEqual(stdout.splitlines(), [self.out_docx])

    def test_fails_naming_both_counts_when_embedded_media_differ_from_image_refs(self):
        with self.assertRaises(SystemExit) as raised:
            self.run_main(embedded_media=1)
        self.assertNotIn(raised.exception.code, (0, None))
        message = str(raised.exception.code)
        self.assertIn("image refs (0)", message)
        self.assertIn("embedded media in docx (1)", message)

    def test_passes_the_reference_doc_and_each_lua_filter_to_pandoc_in_the_given_order(self):
        reference_doc = self.dir / "house-style.docx"
        callouts_filter = self.dir / "callouts.lua"
        page_breaks_filter = self.dir / "page-breaks.lua"
        for path in (reference_doc, callouts_filter, page_breaks_filter):
            path.write_bytes(b"")
        self.run_main("--reference-doc", str(reference_doc),
                      "--lua-filter", str(page_breaks_filter),
                      "--lua-filter", str(callouts_filter))
        self.assertEqual(self.pandoc_calls(), [
            ["pandoc", "-f", "markdown-implicit_figures-raw_html",
             "--reference-doc", str(reference_doc),
             "--lua-filter", str(page_breaks_filter),
             "--lua-filter", str(callouts_filter),
             self.out_md, "-o", self.out_docx]])

    def test_rejects_a_missing_reference_doc_before_rendering_anything(self):
        missing = str(self.dir / "missing-house-style.docx")
        with self.assertRaises(SystemExit) as raised:
            self.run_main("--reference-doc", missing)
        self.assertIn(missing, str(raised.exception.code))
        self.assertEqual(self.calls, [])
        self.assertFalse(self.out_dir.exists())

    def test_rejects_a_missing_lua_filter_before_rendering_anything(self):
        missing = str(self.dir / "missing-callouts.lua")
        with self.assertRaises(SystemExit) as raised:
            self.run_main("--lua-filter", missing)
        self.assertIn(missing, str(raised.exception.code))
        self.assertEqual(self.calls, [])
        self.assertFalse(self.out_dir.exists())


if __name__ == "__main__":
    unittest.main()
