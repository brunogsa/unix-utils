#!/usr/bin/env python3
# test_mkref.py: runs mkref.py over pandoc's own default
# reference.docx and reads back the styles it wrote.
#
# Needs the pandoc binary; a missing one fails every test.
#
# Usage:
#   python3 test_mkref.py
#   pytest test_mkref.py
#
# stdout: unittest results
# exit: 0 when every test passes, 1 otherwise
import importlib
import io
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parent
SCRIPT = SCRIPTS / "mkref.py"
sys.path.insert(0, str(SCRIPTS))
mkref = importlib.import_module("mkref")


def default_reference(path):
    with open(path, "wb") as out:
        subprocess.run(
            ["pandoc", "--print-default-data-file", "reference.docx"],
            stdout=out, check=True)


def rewrite_part(src, dst, part, edit):
    """Copy a docx, passing one part's text through edit."""
    with zipfile.ZipFile(src) as zin, \
            zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == part:
                data = edit(data.decode()).encode()
            zout.writestr(item, data)


def read_part(docx, part):
    with zipfile.ZipFile(docx) as z:
        return z.read(part).decode()


class MkrefTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.source = self.dir / "default.docx"
        self.output = self.dir / "out.docx"
        default_reference(self.source)

    def run_mkref(self):
        arguments = [str(SCRIPT), str(self.source), str(self.output)]
        with patch.object(sys, "argv", arguments), redirect_stdout(io.StringIO()):
            mkref.main()

    def test_adds_the_list_end_style(self):
        self.run_mkref()

        styles = read_part(self.output, "word/styles.xml")
        self.assertIn('w:styleId="ListEnd"', styles)

    def test_prints_the_output_path(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.source), str(self.output)],
            capture_output=True, text=True,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), str(self.output))

    def test_sets_the_house_page_margins(self):
        self.run_mkref()

        document = read_part(self.output, "word/document.xml")
        self.assertIn('w:top="1080"', document)

    def test_exits_non_zero_when_styles_have_no_doc_defaults(self):
        rewrite_part(
            self.source, self.dir / "broken.docx", "word/styles.xml",
            lambda x: x.replace("<w:docDefaults>", "<w:other>")
                       .replace("</w:docDefaults>", "</w:other>"))
        self.source = self.dir / "broken.docx"

        with self.assertRaises(SystemExit) as raised:
            self.run_mkref()

        self.assertIn("docDefaults not found", str(raised.exception.code))

    def test_exits_non_zero_when_the_document_has_no_single_sect_pr(self):
        rewrite_part(
            self.source, self.dir / "broken.docx", "word/document.xml",
            lambda x: x.replace("<w:sectPr>", "<w:sectPrX>"))
        self.source = self.dir / "broken.docx"

        with self.assertRaises(SystemExit) as raised:
            self.run_mkref()

        self.assertIn("expected one sectPr", str(raised.exception.code))


if __name__ == "__main__":
    unittest.main()
