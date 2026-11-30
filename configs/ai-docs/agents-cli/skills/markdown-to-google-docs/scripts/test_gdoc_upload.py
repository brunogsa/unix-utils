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
        self.assertIn(f"/files/{FILE_ID}?", request.full_url)
        self.assertEqual(json.loads(request.data.decode("utf-8")), {"trashed": True})
        self.assertEqual(request.get_header("Content-type"), "application/json")

    def test_reports_the_doc_as_trashed(self):
        _, output = run_delete(FILE_ID)

        self.assertEqual(output, f"trashed {FILE_ID}\n")


def run_with_fake_upload(command, *args):
    """Run a command that uploads, with multipart_upload faked.

    Returns the upload's (method, url, metadata, docx_path).
    """
    with mock.patch.object(_module, "multipart_upload", return_value={}) as upload, \
            contextlib.redirect_stdout(io.StringIO()):
        command(*args)
    return upload.call_args.args


class CreateTest(unittest.TestCase):
    def test_puts_the_doc_in_the_folder_when_a_parent_id_is_given(self):
        method, _, metadata, docx = run_with_fake_upload(
            _module.cmd_create, "in.docx", "My doc", "folder123")

        self.assertEqual(method, "POST")
        self.assertEqual(metadata["parents"], ["folder123"])
        self.assertEqual(metadata["name"], "My doc")
        self.assertEqual(metadata["mimeType"], _module.GDOC_MIME)
        self.assertEqual(docx, "in.docx")

    def test_sends_no_parents_key_when_no_parent_id_is_given(self):
        _, _, metadata, _ = run_with_fake_upload(_module.cmd_create, "in.docx", "My doc")

        self.assertNotIn("parents", metadata)

    def test_asks_drive_to_support_shared_drives(self):
        _, url, _, _ = run_with_fake_upload(_module.cmd_create, "in.docx", "My doc", "folder123")

        self.assertIn("&supportsAllDrives=true", url)


class SharedDriveFlagTest(unittest.TestCase):
    def test_update_asks_drive_to_support_shared_drives(self):
        _, url, _, _ = run_with_fake_upload(_module.cmd_update, FILE_ID, "in.docx")

        self.assertIn("supportsAllDrives=true", url)

    def test_trash_asks_drive_to_support_shared_drives(self):
        request, _ = run_delete(FILE_ID)

        self.assertIn("supportsAllDrives=true", request.full_url)


if __name__ == "__main__":
    unittest.main()
