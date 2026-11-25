#!/usr/bin/env python3
# test_gdoc_upload.py: tests the Drive calls of gdoc_upload.py,
# with the HTTP call and the gcloud token both faked.
#
# Usage:
#   python3 test_gdoc_upload.py
#   pytest test_gdoc_upload.py
#
# stdout: unittest results
# exit: 0 when every test passes, 1 otherwise
import contextlib
import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest import mock

# Load the script by path: pytest's importlib mode puts no
# scripts dir on sys.path, so a plain import fails there.
SCRIPT = Path(__file__).resolve().parent / "gdoc_upload.py"
_spec = importlib.util.spec_from_file_location("gdoc_upload", SCRIPT)
if _spec is None or _spec.loader is None:
    raise ImportError(f"cannot load {SCRIPT}")
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)

FILE_ID = "1aBcD2eFgH3iJkL4mNoP5qRsT6uVwX7yZ"
FAKE_TOKEN = "ya29.fake-test-token"


def run_delete(file_id):
    """Run cmd_delete with HTTP and token faked.

    Returns the sent request and the printed stdout.
    """
    stdout = io.StringIO()
    with mock.patch.object(_module, "token", return_value=FAKE_TOKEN), \
            mock.patch.object(_module.urllib.request, "urlopen") as urlopen, \
            contextlib.redirect_stdout(stdout):
        _module.cmd_delete(file_id)
    request = urlopen.call_args.args[0]
    return request, stdout.getvalue()


class DeleteTest(unittest.TestCase):
    def test_moves_the_doc_to_the_trash_instead_of_deleting_it_for_good(self):
        request, _ = run_delete(FILE_ID)

        self.assertEqual(request.get_method(), "PATCH")
        self.assertTrue(request.full_url.endswith(f"/files/{FILE_ID}"))
        self.assertEqual(json.loads(request.data.decode("utf-8")), {"trashed": True})
        self.assertEqual(request.get_header("Content-type"), "application/json")

    def test_reports_the_doc_as_trashed(self):
        _, output = run_delete(FILE_ID)

        self.assertEqual(output, f"trashed {FILE_ID}\n")


if __name__ == "__main__":
    unittest.main()
