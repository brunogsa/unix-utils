import importlib
import os
from pathlib import Path
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli = importlib.import_module("python_cli").run_python_cli

SCRIPT = Path(__file__).resolve().parents[1] / "review-diff" / "extract-skipped-files.py"
COMMAND = [sys.executable, str(SCRIPT)]


def run(*args, stdin=b""):
    return subprocess.run([*COMMAND, *args], input=stdin, capture_output=True, check=False)


def diff(*lines):
    return b"".join(line + b"\n" for line in lines)


def skipped(tmp_path, patch):
    """Run the script on a diff file and return (binary,
    deleted) list bytes."""
    diff_file = tmp_path / "pr.diff"
    diff_file.write_bytes(patch)
    out_dir = tmp_path / "out"
    result = run_python_cli(SCRIPT, diff_file, out_dir)
    assert result.returncode == 0, result.stderr
    assert result.stdout == ""
    assert result.stderr == ""
    return (out_dir / "skipped-binary.txt").read_bytes(), (out_dir / "skipped-deleted.txt").read_bytes()


MIXED = diff(
    b"diff --git a/assets/logo.png b/assets/logo.png",
    b"index 1111111..2222222 100644",
    b"Binary files a/assets/logo.png and b/assets/logo.png differ",
    b"diff --git a/legacy/cron.sh b/legacy/cron.sh",
    b"deleted file mode 100755",
    b"index 9f8e7d6..0000000",
    b"--- a/legacy/cron.sh",
    b"+++ /dev/null",
    b"@@ -1,2 +0,0 @@",
    b"-#!/bin/sh",
    b"-run-nightly",
    b"diff --git a/lib/old_name.py b/lib/new_name.py",
    b"similarity index 100%",
    b"rename from lib/old_name.py",
    b"rename to lib/new_name.py",
    b"diff --git a/docs/setup.md b/docs/setup.md",
    b"new file mode 100644",
    b"index 0000000..5f1d0ec",
    b"--- /dev/null",
    b"+++ b/docs/setup.md",
    b"@@ -0,0 +1 @@",
    b"+# Setup",
    b"diff --git a/app.js b/app.js",
    b"--- a/app.js",
    b"+++ b/app.js",
    b"@@ -1 +1,2 @@",
    b" const app = start();",
    b"+app.listen(8080);",
)


class TestHappyPath:
    def test_lists_only_the_binary_file_as_binary_skipping_renamed_new_and_text_files(self, tmp_path):
        binary, _ = skipped(tmp_path, MIXED)

        assert binary == b"assets/logo.png\n"

    def test_lists_only_the_deleted_file_as_deleted_skipping_renamed_new_and_text_files(self, tmp_path):
        _, deleted = skipped(tmp_path, MIXED)

        assert deleted == b"legacy/cron.sh\n"

    def test_writes_both_lists_empty_for_an_empty_diff(self, tmp_path):
        assert skipped(tmp_path, b"") == (b"", b"")

    def test_creates_a_missing_nested_output_directory(self, tmp_path):
        diff_file = tmp_path / "pr.diff"
        diff_file.write_bytes(MIXED)
        out_dir = tmp_path / "work" / "pr-42"

        result = run(str(diff_file), str(out_dir))

        assert result.returncode == 0
        assert (out_dir / "skipped-binary.txt").read_bytes() == b"assets/logo.png\n"

    def test_reads_the_diff_from_stdin_for_both_lists_when_given_a_dash(self, tmp_path):
        out_dir = tmp_path / "out"

        result = run("-", str(out_dir), stdin=MIXED)

        assert result.returncode == 0
        assert (out_dir / "skipped-binary.txt").read_bytes() == b"assets/logo.png\n"
        assert (out_dir / "skipped-deleted.txt").read_bytes() == b"legacy/cron.sh\n"


class TestBinaryFiles:
    def test_lists_a_new_binary_file_by_its_new_path(self, tmp_path):
        patch = diff(
            b"diff --git a/assets/icon.png b/assets/icon.png",
            b"new file mode 100644",
            b"index 0000000..3333333",
            b"Binary files /dev/null and b/assets/icon.png differ",
        )

        assert skipped(tmp_path, patch) == (b"assets/icon.png\n", b"")

    def test_lists_a_file_a_binary_diff_carries_as_a_git_binary_patch(self, tmp_path):
        patch = diff(
            b"diff --git a/assets/logo.png b/assets/logo.png",
            b"index 8352675d67aed6625ece79af41c27fdb4ee2e867..95d586e774a04676a07a142f0e2f97a4f32562cb 100644",
            b"GIT binary patch",
            b"literal 4",
            b"LcmZSJWMT#Y044wr",
            b"",
            b"literal 3",
            b"KcmZQzWC8#H2LJ>B",
            b"",
        )

        assert skipped(tmp_path, patch) == (b"assets/logo.png\n", b"")

    def test_lists_a_deleted_file_a_binary_diff_carries_as_a_git_binary_patch_in_both_lists(self, tmp_path):
        patch = diff(
            b"diff --git a/assets/old.png b/assets/old.png",
            b"deleted file mode 100644",
            b"index 8352675d67aed6625ece79af41c27fdb4ee2e867..0000000000000000000000000000000000000000",
            b"GIT binary patch",
            b"literal 0",
            b"HcmV?d00001",
            b"",
            b"literal 3",
            b"KcmZQzWC8#H2LJ>B",
            b"",
        )

        assert skipped(tmp_path, patch) == (b"assets/old.png\n", b"assets/old.png\n")

    def test_keeps_the_whole_binary_path_when_it_contains_the_word_and(self, tmp_path):
        patch = diff(
            b"diff --git a/art/cats and dogs.png b/art/cats and dogs.png",
            b"index 4444444..5555555 100644",
            b"Binary files a/art/cats and dogs.png and b/art/cats and dogs.png differ",
        )

        assert skipped(tmp_path, patch) == (b"art/cats and dogs.png\n", b"")

    def test_decodes_a_quoted_non_ascii_binary_path_to_utf8(self, tmp_path):
        patch = diff(
            b'diff --git "a/img/caf\\303\\251.png" "b/img/caf\\303\\251.png"',
            b"index 6666666..7777777 100644",
            b'Binary files "a/img/caf\\303\\251.png" and "b/img/caf\\303\\251.png" differ',
        )

        assert skipped(tmp_path, patch) == (b"img/caf\xc3\xa9.png\n", b"")

    def test_keeps_a_newline_in_a_quoted_binary_path_escaped_so_it_cannot_forge_a_list_line(self, tmp_path):
        patch = diff(
            b'diff --git "a/x.png\\nsecrets/key.pem" "b/x.png\\nsecrets/key.pem"',
            b"index 6666666..7777777 100644",
            b'Binary files "a/x.png\\nsecrets/key.pem" and "b/x.png\\nsecrets/key.pem" differ',
        )

        assert skipped(tmp_path, patch) == (b"x.png\\012secrets/key.pem\n", b"")

    def test_keeps_a_carriage_return_in_a_quoted_deleted_path_escaped(self, tmp_path):
        patch = diff(
            b'diff --git "a/old\\rname.txt" "b/old\\rname.txt"',
            b"deleted file mode 100644",
            b"index 9f8e7d6..0000000",
            b'--- "a/old\\rname.txt"',
            b"+++ /dev/null",
            b"@@ -1 +0,0 @@",
            b"-gone",
        )

        assert skipped(tmp_path, patch) == (b"", b"old\\015name.txt\n")


class TestDeletedFiles:
    def test_lists_a_deleted_binary_file_in_both_lists(self, tmp_path):
        patch = diff(
            b"diff --git a/assets/old.png b/assets/old.png",
            b"deleted file mode 100644",
            b"index 8888888..0000000",
            b"Binary files a/assets/old.png and /dev/null differ",
        )

        assert skipped(tmp_path, patch) == (b"assets/old.png\n", b"assets/old.png\n")

    def test_lists_a_deleted_empty_file_that_has_no_hunk(self, tmp_path):
        patch = diff(
            b"diff --git a/config/.keep b/config/.keep",
            b"deleted file mode 100644",
            b"index e69de29..0000000",
        )

        assert skipped(tmp_path, patch) == (b"", b"config/.keep\n")

    def test_keeps_the_whole_deleted_path_when_it_contains_spaces(self, tmp_path):
        patch = diff(
            b"diff --git a/docs/old notes.md b/docs/old notes.md",
            b"deleted file mode 100644",
            b"index 9999999..0000000",
            b"--- a/docs/old notes.md\t",
            b"+++ /dev/null",
            b"@@ -1 +0,0 @@",
            b"-# Old notes",
        )

        assert skipped(tmp_path, patch) == (b"", b"docs/old notes.md\n")

    def test_decodes_a_quoted_non_ascii_deleted_path_to_utf8(self, tmp_path):
        patch = diff(
            b'diff --git "a/docs/caf\\303\\251.md" "b/docs/caf\\303\\251.md"',
            b"deleted file mode 100644",
            b"index abcdef0..0000000",
            b'--- "a/docs/caf\\303\\251.md"',
            b"+++ /dev/null",
            b"@@ -1 +0,0 @@",
            b"-# Caf\xc3\xa9",
        )

        assert skipped(tmp_path, patch) == (b"", b"docs/caf\xc3\xa9.md\n")

    def test_does_not_list_a_kept_file_whose_added_line_reads_like_a_deletion_header(self, tmp_path):
        patch = diff(
            b"diff --git a/notes.txt b/notes.txt",
            b"--- a/notes.txt",
            b"+++ b/notes.txt",
            b"@@ -1 +1,2 @@",
            b" header",
            b"+++ /dev/null",
        )

        assert skipped(tmp_path, patch) == (b"", b"")


class TestFailures:
    def test_fails_without_writing_lists_when_the_diff_file_is_missing(self, tmp_path):
        missing = tmp_path / "absent.diff"
        out_dir = tmp_path / "out"

        result = run(str(missing), str(out_dir))

        assert result.returncode == 2
        assert str(missing).encode() in result.stderr
        assert not out_dir.exists()

    def test_fails_when_the_output_path_is_an_existing_file(self, tmp_path):
        diff_file = tmp_path / "pr.diff"
        diff_file.write_bytes(MIXED)
        blocker = tmp_path / "out"
        blocker.write_text("not a directory")

        result = run(str(diff_file), str(blocker))

        assert result.returncode == 1
        assert str(blocker).encode() in result.stderr

    @pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permissions")
    def test_fails_when_the_output_directory_is_not_writable(self, tmp_path):
        diff_file = tmp_path / "pr.diff"
        diff_file.write_bytes(MIXED)
        out_dir = tmp_path / "locked"
        out_dir.mkdir()
        out_dir.chmod(0o500)
        try:
            result = run(str(diff_file), str(out_dir))
        finally:
            out_dir.chmod(0o700)

        assert result.returncode == 1
        assert str(out_dir).encode() in result.stderr

    def test_rejects_a_call_without_the_output_directory_with_usage_on_stderr(self, tmp_path):
        result = run(str(tmp_path / "pr.diff"))

        assert result.returncode == 1
        assert result.stdout == b""
        assert b"usage:" in result.stderr

    def test_prints_its_help_on_stdout_for_the_help_flag(self):
        for flag in ("-h", "--help"):
            result = run(flag)

            assert result.returncode == 0
            assert result.stdout.startswith(b"extract-skipped-files")
            assert b"Usage:" in result.stdout
