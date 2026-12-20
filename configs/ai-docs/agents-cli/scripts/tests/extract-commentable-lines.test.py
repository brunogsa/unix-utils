from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from python_cli import fresh_package, run_python_cli_bytes


SCRIPT = Path(__file__).resolve().parents[1] / "review-diff" / "extract-commentable-lines.py"
COMMAND = [sys.executable, str(SCRIPT)]


def run(*args, stdin=b""):
    return subprocess.run([*COMMAND, *args], input=stdin, capture_output=True, check=False)


def diff(*lines):
    return b"".join(line + b"\n" for line in lines)


def commentable(tmp_path, patch):
    diff_file = tmp_path / "pr.diff"
    diff_file.write_bytes(patch)
    with fresh_package("unified_diff"):
        result = run_python_cli_bytes(SCRIPT, diff_file)
    assert result.returncode == 0, result.stderr
    assert result.stderr == b""
    return result.stdout


MULTI_FILE = diff(
    b"diff --git a/src/billing/invoice.py b/src/billing/invoice.py",
    b"index 3b18e51..a9c2f04 100644",
    b"--- a/src/billing/invoice.py",
    b"+++ b/src/billing/invoice.py",
    b"@@ -2,4 +2,5 @@ import decimal",
    b" def total(items):",
    b"-    return sum(items)",
    b"+    subtotal = sum(items)",
    b"+    return round(subtotal, 2)",
    b" ",
    b" ",
    b"@@ -20,3 +21,3 @@ def tax(amount):",
    b"     rate = 0.18",
    b"-    return amount * rate",
    b"+    return round(amount * rate, 2)",
    b"     # end",
    b"diff --git a/README.md b/README.md",
    b"index 0c1d2e3..4f5a6b7 100644",
    b"--- a/README.md",
    b"+++ b/README.md",
    b"@@ -1 +1,2 @@",
    b" # Billing",
    b"+Invoice totals are rounded to cents.",
)


class TestHappyPath:
    def test_numbers_each_added_line_by_its_new_file_line_across_hunks_and_files(self, tmp_path):
        assert commentable(tmp_path, MULTI_FILE) == (
            b"src/billing/invoice.py:3\n"
            b"src/billing/invoice.py:4\n"
            b"src/billing/invoice.py:22\n"
            b"README.md:2\n"
        )

    def test_reads_the_diff_from_stdin_when_given_a_dash(self):
        result = run("-", stdin=MULTI_FILE)

        assert result.returncode == 0
        assert result.stdout.splitlines() == [
            b"src/billing/invoice.py:3",
            b"src/billing/invoice.py:4",
            b"src/billing/invoice.py:22",
            b"README.md:2",
        ]

    def test_lists_every_line_of_a_new_file_from_line_one(self, tmp_path):
        patch = diff(
            b"diff --git a/docs/setup.md b/docs/setup.md",
            b"new file mode 100644",
            b"index 0000000..5f1d0ec",
            b"--- /dev/null",
            b"+++ b/docs/setup.md",
            b"@@ -0,0 +1,3 @@",
            b"+# Setup",
            b"+",
            b"+Run ./install.sh",
        )

        assert commentable(tmp_path, patch) == b"docs/setup.md:1\ndocs/setup.md:2\ndocs/setup.md:3\n"

    def test_anchors_a_renamed_file_on_its_new_path(self, tmp_path):
        patch = diff(
            b"diff --git a/lib/old_name.py b/lib/new_name.py",
            b"similarity index 88%",
            b"rename from lib/old_name.py",
            b"rename to lib/new_name.py",
            b"index 1a2b3c4..5d6e7f8 100644",
            b"--- a/lib/old_name.py",
            b"+++ b/lib/new_name.py",
            b"@@ -10,2 +10,2 @@ class Loader:",
            b"     def load(self):",
            b"-        return None",
            b"+        return self.cache",
        )

        assert commentable(tmp_path, patch) == b"lib/new_name.py:11\n"

    def test_does_not_count_the_no_newline_at_end_of_file_marker_as_a_line(self, tmp_path):
        patch = diff(
            b"diff --git a/VERSION b/VERSION",
            b"--- a/VERSION",
            b"+++ b/VERSION",
            b"@@ -1 +1,2 @@",
            b"-1.4.2",
            b"\\ No newline at end of file",
            b"+1.4.3",
            b"+build 7",
            b"\\ No newline at end of file",
        )

        assert commentable(tmp_path, patch) == b"VERSION:1\nVERSION:2\n"

    def test_skips_a_deleted_file_and_keeps_counting_the_file_after_it(self, tmp_path):
        patch = diff(
            b"diff --git a/legacy/cron.sh b/legacy/cron.sh",
            b"deleted file mode 100755",
            b"index 9f8e7d6..0000000",
            b"--- a/legacy/cron.sh",
            b"+++ /dev/null",
            b"@@ -1,2 +0,0 @@",
            b"-#!/bin/sh",
            b"-run-nightly",
            b"diff --git a/Makefile b/Makefile",
            b"--- a/Makefile",
            b"+++ b/Makefile",
            b"@@ -4,2 +4,3 @@ test:",
            b" \tpytest",
            b"+\truff check",
            b" lint:",
        )

        assert commentable(tmp_path, patch) == b"Makefile:5\n"

    def test_skips_a_binary_file_and_keeps_counting_the_file_after_it(self, tmp_path):
        patch = diff(
            b"diff --git a/assets/logo.png b/assets/logo.png",
            b"index 1111111..2222222 100644",
            b"Binary files a/assets/logo.png and b/assets/logo.png differ",
            b"diff --git a/app.js b/app.js",
            b"--- a/app.js",
            b"+++ b/app.js",
            b"@@ -1 +1,2 @@",
            b" const app = start();",
            b"+app.listen(8080);",
        )

        assert commentable(tmp_path, patch) == b"app.js:2\n"

    def test_counts_lines_of_a_file_with_windows_line_endings(self, tmp_path):
        patch = diff(
            b"diff --git a/win.txt b/win.txt",
            b"--- a/win.txt",
            b"+++ b/win.txt",
            b"@@ -1,2 +1,2 @@",
            b" first\r",
            b"-second\r",
            b"+second line\r",
        )

        assert commentable(tmp_path, patch) == b"win.txt:2\n"

    def test_prints_nothing_for_an_empty_diff(self, tmp_path):
        assert commentable(tmp_path, b"") == b""


class TestUnusualPaths:
    def test_keeps_the_whole_path_when_it_contains_spaces(self, tmp_path):
        patch = diff(
            b"diff --git a/docs/release notes.md b/docs/release notes.md",
            b"index 7a8b9c0..1d2e3f4 100644",
            b"--- a/docs/release notes.md\t",
            b"+++ b/docs/release notes.md\t",
            b"@@ -1 +1,2 @@",
            b" # Release notes",
            b"+- Faster invoice export",
        )

        assert commentable(tmp_path, patch) == b"docs/release notes.md:2\n"

    def test_decodes_a_quoted_non_ascii_path_to_utf8(self, tmp_path):
        patch = diff(
            b"diff --git a/README.md b/README.md",
            b"--- a/README.md",
            b"+++ b/README.md",
            b"@@ -1 +1,2 @@",
            b" # Menu",
            b"+See the caf\xc3\xa9 page.",
            b'diff --git "a/docs/caf\\303\\251.md" "b/docs/caf\\303\\251.md"',
            b'--- "a/docs/caf\\303\\251.md"',
            b'+++ "b/docs/caf\\303\\251.md"',
            b"@@ -1 +1,2 @@",
            b" # Caf\xc3\xa9",
            b"+Espresso 2.50",
        )

        assert commentable(tmp_path, patch) == b"README.md:2\ndocs/caf\xc3\xa9.md:2\n"

    def test_keeps_a_newline_in_a_quoted_path_escaped_so_it_cannot_forge_an_output_line(self, tmp_path):
        patch = diff(
            b'diff --git "a/n.md\\nforged.md:9" "b/n.md\\nforged.md:9"',
            b'--- "a/n.md\\nforged.md:9"',
            b'+++ "b/n.md\\nforged.md:9"',
            b"@@ -1 +1,2 @@",
            b" # Title",
            b"+Body",
        )

        assert commentable(tmp_path, patch) == b"n.md\\012forged.md:9:2\n"

    def test_unescapes_quotes_and_backslashes_in_a_quoted_path(self, tmp_path):
        patch = diff(
            b'diff --git "a/notes/say \\"hi\\" \\\\ bye.txt" "b/notes/say \\"hi\\" \\\\ bye.txt"',
            b'--- "a/notes/say \\"hi\\" \\\\ bye.txt"\t',
            b'+++ "b/notes/say \\"hi\\" \\\\ bye.txt"\t',
            b"@@ -0,0 +1 @@",
            b"+hello",
        )

        assert commentable(tmp_path, patch) == b'notes/say "hi" \\ bye.txt:1\n'


class TestHunkBody:
    def test_counts_an_added_line_whose_text_starts_like_a_file_header(self, tmp_path):
        patch = diff(
            b"diff --git a/tests/fixtures/merge.diff b/tests/fixtures/merge.diff",
            b"new file mode 100644",
            b"--- /dev/null",
            b"+++ b/tests/fixtures/merge.diff",
            b"@@ -0,0 +1,4 @@",
            b"+diff --cc merge.c",
            b"++++ b/merge.c",
            b"+++ int resolved = 1;",
            b"+end",
        )

        assert commentable(tmp_path, patch) == (
            b"tests/fixtures/merge.diff:1\n"
            b"tests/fixtures/merge.diff:2\n"
            b"tests/fixtures/merge.diff:3\n"
            b"tests/fixtures/merge.diff:4\n"
        )


class TestFailures:
    def test_fails_with_the_path_named_when_the_diff_file_is_missing(self, tmp_path):
        missing = tmp_path / "absent.diff"

        result = run(str(missing))

        assert result.returncode == 2
        assert result.stdout == b""
        assert str(missing).encode() in result.stderr

    def test_rejects_a_call_without_the_diff_argument_with_usage_on_stderr(self):
        result = run()

        assert result.returncode == 1
        assert result.stdout == b""
        assert b"usage:" in result.stderr

    def test_rejects_a_call_with_an_extra_argument_with_usage_on_stderr(self, tmp_path):
        result = run(str(tmp_path / "a.diff"), str(tmp_path / "b.diff"))

        assert result.returncode == 1
        assert result.stdout == b""
        assert b"usage:" in result.stderr

    def test_prints_its_help_on_stdout_for_the_help_flag(self):
        for flag in ("-h", "--help"):
            result = run(flag)

            assert result.returncode == 0
            assert result.stdout.startswith(b"extract-commentable-lines")
            assert b"Usage:" in result.stdout
