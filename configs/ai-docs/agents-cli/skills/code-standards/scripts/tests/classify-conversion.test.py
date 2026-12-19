import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
SCRIPT = SCRIPTS / "classify-conversion.py"

LINE_CAP = 128


def _write_script(tmp_path, name, lines):
    """Write a fixture script from physical lines, return its
    path."""
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _script_with_line_count(tmp_path, name, line_count, body_lines=()):
    """Build a fixture with an exact physical line count, padded
    with plain echo lines that carry none of the four risky
    constructs, so only the line count itself can trigger
    convert."""
    lines = ["#!/usr/bin/env bash", *body_lines]
    while len(lines) < line_count:
        lines.append(f"echo 'padding line {len(lines)}'")
    return _write_script(tmp_path, name, lines[:line_count])


def _run(*args):
    spec = importlib.util.spec_from_file_location("classify-conversion", SCRIPT)
    assert spec is not None and spec.loader is not None
    classifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(classifier)
    arguments = list(map(str, args))
    with redirect_stdout(StringIO()) as stdout, redirect_stderr(StringIO()) as stderr:
        status = classifier.main(arguments)
    return subprocess.CompletedProcess(arguments, status, stdout.getvalue(), stderr.getvalue())


def _single_result(result):
    assert result.returncode == 0, result.stderr
    lines = [line for line in result.stdout.splitlines() if line.strip()]
    assert len(lines) == 1, f"expected exactly one JSON line, got: {lines!r}"
    return json.loads(lines[0])


class _TempDirTestCase(unittest.TestCase):
    """Gives each test its own temp dir, reachable as
    `self._tmp()`. Written once and inherited by all three
    classes here, so a change to how the temp dir is created or
    torn down can't land in one class and silently miss the
    other two."""

    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self._tmpdir.cleanup()

    def _tmp(self):
        return Path(self._tmpdir.name)


class TestClassifyConversionHappy(_TempDirTestCase):
    def test_should_return_py_as_the_target_language_when_the_script_carries_no_requires_npm_header(self):
        tmp_path = self._tmp()

        # Also embeds awk so this row's verdict is convert -
        # only a convert row keeps its target_language (a
        # stays-sh row gets None regardless of what
        # get_target_language would have returned).
        script = _write_script(tmp_path, "plain.sh", [
            "#!/usr/bin/env bash",
            "awk '{print}' x",
            "echo hello",
        ])
        payload = _single_result(_run(script))
        self.assertEqual(payload["verdict"], "convert")
        self.assertEqual(payload["target_language"], "py")

    def test_should_return_js_as_the_target_language_when_the_scripts_requires_npm_header_names_an_npm_package_pythons_stdlib_cannot_replace(self):
        tmp_path = self._tmp()

        # Also embeds awk so this row's verdict is convert - see
        # the sibling py-target test above for why that matters.
        script = _write_script(tmp_path, "needs-lexer.sh", [
            "#!/usr/bin/env bash",
            "# Requires-npm: typescript - needs a real TS lexer to tell",
            "# a comment from // inside a string literal",
            "awk '{print}' x",
            "echo hello",
        ])
        payload = _single_result(_run(script))
        self.assertEqual(payload["verdict"], "convert")
        self.assertEqual(payload["target_language"], "js")

    def test_should_return_no_target_language_when_the_script_stays_sh_and_is_never_converted(self):
        tmp_path = self._tmp()
        script = _write_script(tmp_path, "short-glue.sh", [
            "#!/usr/bin/env bash", "echo hello",
        ])
        result = subprocess.run(
            [sys.executable, str(CHECKOUT_SCRIPTS / SCRIPT.name), str(script)],
            capture_output=True, text=True,
        )
        payload = _single_result(result)
        self.assertEqual(payload["verdict"], "stays-sh")
        self.assertIsNone(payload["target_language"])

    def test_should_classify_convert_when_an_embedded_awk_appears_below_the_line_cap(self):
        tmp_path = self._tmp()
        script = _write_script(tmp_path, "uses-awk.sh", [
            "#!/usr/bin/env bash",
            "awk '{print $1}' input.txt",
        ])
        payload = _single_result(_run(script))
        self.assertEqual(payload["verdict"], "convert")

    def test_should_classify_convert_when_an_embedded_jq_appears_below_the_line_cap(self):
        tmp_path = self._tmp()
        script = _write_script(tmp_path, "uses-jq.sh", [
            "#!/usr/bin/env bash",
            "jq '.name' input.json",
        ])
        payload = _single_result(_run(script))
        self.assertEqual(payload["verdict"], "convert")

    def test_should_classify_convert_when_a_sed_e_call_appears_below_the_line_cap(self):
        tmp_path = self._tmp()
        script = _write_script(tmp_path, "uses-sed.sh", [
            "#!/usr/bin/env bash",
            "sed -E 's/(foo)/\\1bar/' input.txt",
        ])
        payload = _single_result(_run(script))
        self.assertEqual(payload["verdict"], "convert")

    def test_should_classify_convert_when_a_here_doc_appears_below_the_line_cap(self):
        tmp_path = self._tmp()
        script = _write_script(tmp_path, "uses-heredoc.sh", [
            "#!/usr/bin/env bash",
            "cat <<EOF",
            "hello",
            "EOF",
        ])
        payload = _single_result(_run(script))
        self.assertEqual(payload["verdict"], "convert")

    def test_should_classify_stays_sh_when_no_risky_construct_appears_and_the_file_is_under_the_line_cap(self):
        tmp_path = self._tmp()
        script = _write_script(tmp_path, "short-glue.sh", [
            "#!/usr/bin/env bash", "echo starting", "echo done",
        ])
        payload = _single_result(_run(script))
        self.assertEqual(payload["verdict"], "stays-sh")

    def test_should_classify_convert_on_the_line_cap_trigger_alone_when_the_file_exceeds_128_lines_with_no_risky_construct(self):
        tmp_path = self._tmp()
        script = _script_with_line_count(tmp_path, "long-plain.sh", LINE_CAP + 1)
        payload = _single_result(_run(script))
        self.assertEqual(payload["verdict"], "convert")

    def test_should_classify_excluded_when_the_file_is_install_sh_in_any_covered_repo(self):
        tmp_path = self._tmp()

        # Body deliberately carries a risky construct and
        # exceeds the cap - proving the exclusion overrides the
        # ordinary triggers rather than happening to agree with
        # them.
        body = ["awk '{print}' x"] + [f"echo {i}" for i in range(LINE_CAP)]
        script = _write_script(tmp_path, "install.sh", ["#!/usr/bin/env bash", *body])
        payload = _single_result(_run(script))
        self.assertEqual(payload["verdict"], "excluded")

    def test_should_classify_convert_for_a_once_per_event_hook_under_the_ordinary_line_cap_trigger(self):
        tmp_path = self._tmp()
        script = _script_with_line_count(
            tmp_path, "claude-markdown-standards-stop-hook.sh", LINE_CAP + 1,
        )
        payload = _single_result(_run(script))
        self.assertEqual(payload["verdict"], "convert")

    def test_should_accumulate_results_across_multiple_tree_roots_when_the_tree_flag_is_repeated(self):
        tmp_path = self._tmp()
        repo_a = tmp_path / "repo-a"
        repo_b = tmp_path / "repo-b"
        _write_script(repo_a, "converts.sh", [
            "#!/usr/bin/env bash", "awk '{print}' x",
        ])
        _write_script(repo_b, "stays.sh", [
            "#!/usr/bin/env bash", "echo fine",
        ])

        result = _run("--tree", repo_a, "--tree", repo_b)
        self.assertEqual(result.returncode, 0, result.stderr)

        lines = [line for line in result.stdout.splitlines() if line.strip()]
        payloads = [json.loads(line) for line in lines]
        self.assertEqual(len(payloads), 2)

        by_name = {Path(p["path"]).name: p for p in payloads}
        self.assertEqual(by_name["converts.sh"]["verdict"], "convert")
        self.assertEqual(by_name["converts.sh"]["tree_root"], str(repo_a))
        self.assertEqual(by_name["stays.sh"]["verdict"], "stays-sh")
        self.assertEqual(by_name["stays.sh"]["tree_root"], str(repo_b))


class TestClassifyConversionCorner(_TempDirTestCase):
    def test_should_classify_stays_sh_when_no_risky_construct_appears_and_the_file_is_exactly_128_lines(self):
        tmp_path = self._tmp()
        script = _script_with_line_count(tmp_path, "exactly-cap.sh", LINE_CAP)
        payload = _single_result(_run(script))
        self.assertEqual(payload["verdict"], "stays-sh")

    def test_should_classify_stays_sh_when_the_only_unusual_construct_is_a_trap_under_the_line_cap(self):
        tmp_path = self._tmp()
        script = _write_script(tmp_path, "traps-only.sh", [
            "#!/usr/bin/env bash",
            "trap 'echo cleanup' EXIT",
            "echo working",
        ])
        payload = _single_result(_run(script))
        self.assertEqual(payload["verdict"], "stays-sh")

    def test_should_return_py_when_the_script_carries_no_requires_npm_header_regardless_of_workload_shape(self):
        tmp_path = self._tmp()

        # Heavy workload - over the cap AND carrying a risky
        # construct - but still no Requires-npm header.
        body = ["awk '{print}' x"] + [f"echo {i}" for i in range(LINE_CAP)]
        script = _write_script(tmp_path, "heavy-no-header.sh", ["#!/usr/bin/env bash", *body])
        payload = _single_result(_run(script))
        self.assertEqual(payload["target_language"], "py")

    def test_should_classify_excluded_for_the_vendored_cluster_node_modules_and_the_stale_worktree(self):
        tmp_path = self._tmp()
        vendored = _write_script(
            tmp_path, "skill-standards/scripts/vendored.sh",
            ["#!/usr/bin/env bash", "echo vendored"],
        )
        bundled = _write_script(
            tmp_path, "doc-standards/scripts/node_modules/typescript/lib/tsc.js",
            ["// bundled compiler payload"],
        )
        stale = _write_script(
            tmp_path, ".claude/worktrees/stacked-prs-pr2/dup.sh",
            ["#!/usr/bin/env bash", "echo stale"],
        )

        for path in (vendored, bundled, stale):
            payload = _single_result(_run(path))
            self.assertEqual(
                payload["verdict"], "excluded",
                msg=f"{path} did not classify excluded: {payload}",
            )


@pytest.mark.parametrize(
    ("options", "name", "diagnostic"),
    [
        pytest.param((), "missing.sh", "error: no such file", id="missing-script"),
        pytest.param(("--tree",), "missing", "error: no such directory", id="missing-tree"),
    ],
)
def test_names_the_missing_input_without_printing_a_classification(tmp_path, options, name, diagnostic):
    path = tmp_path / name
    result = _run(*options, path)

    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.strip() == f"{diagnostic}: {path}"


class TestClassifyConversionFailure(_TempDirTestCase):
    def test_should_explain_the_missing_separator_in_an_individual_script_header(self):
        script = _write_script(self._tmp(), "malformed-header.sh", [
            "#!/usr/bin/env bash", "# Requires-npm: typescript", "echo broken",
        ])

        result = _run(script)

        self.assertEqual(result.returncode, 1)
        self.assertIn("with a spaced hyphen", result.stderr)
        self.assertIn("typescript", result.stderr)

    def test_should_exit_non_zero_when_a_scripts_requires_npm_header_names_no_npm_package_or_carries_an_empty_stdlib_gap(self):
        tmp_path = self._tmp()
        no_package = _write_script(tmp_path, "no-package.sh", [
            "#!/usr/bin/env bash",
            "# Requires-npm:  - needs something Python cannot do",
            "echo hello",
        ])
        no_gap = _write_script(tmp_path, "no-gap.sh", [
            "#!/usr/bin/env bash",
            "# Requires-npm: typescript - ",
            "echo hello",
        ])

        for path in (no_package, no_gap):
            result = _run(path)
            self.assertNotEqual(
                result.returncode, 0,
                msg=f"{path} was expected to fail but exited 0: {result.stdout}",
            )
            self.assertTrue(result.stderr.strip(), msg=f"{path} exit had no stderr message")

    def test_should_exit_non_zero_when_the_requires_npm_header_is_empty_even_if_a_later_comment_line_contains_an_em_dash(self):
        tmp_path = self._tmp()

        # The header line has nothing after the colon. A regex
        # that lets \s* cross the newline reads the em-dash
        # comment below as the header's own content instead of
        # treating the header as empty.
        script = _write_script(tmp_path, "leaks-into-next-line.sh", [
            "#!/usr/bin/env bash",
            "# Requires-npm:",
            "# see docs - this script has no npm need at all",
            "echo hi",
        ])

        result = _run(script)
        self.assertNotEqual(
            result.returncode, 0,
            msg=f"{script} was expected to fail but exited 0: {result.stdout}",
        )
        self.assertTrue(result.stderr.strip(), msg=f"{script} exit had no stderr message")

    def test_should_still_report_the_well_formed_scripts_when_one_tree_member_has_a_malformed_requires_npm_header(self):
        tmp_path = self._tmp()
        _write_script(tmp_path, "well-formed-a.sh", [
            "#!/usr/bin/env bash", "echo a",
        ])
        _write_script(tmp_path, "well-formed-b.sh", [
            "#!/usr/bin/env bash", "awk '{print}' a",
        ])
        _write_script(tmp_path, "malformed-header.sh", [
            "#!/usr/bin/env bash",
            "# Requires-npm: typescript",
            "echo broken",
        ])

        result = _run("--tree", tmp_path)

        # The malformed header must still fail the run - losing
        # this signal would trade one silent failure for
        # another.
        self.assertNotEqual(
            result.returncode, 0,
            msg=f"expected non-zero exit but got 0: {result.stdout}",
        )
        self.assertIn("malformed-header.sh", result.stderr)
        self.assertIn("with a spaced hyphen", result.stderr)

        lines = [line for line in result.stdout.splitlines() if line.strip()]
        payloads = [json.loads(line) for line in lines]
        by_name = {Path(p["path"]).name: p for p in payloads}

        self.assertIn("well-formed-a.sh", by_name)
        self.assertIn("well-formed-b.sh", by_name)
        self.assertNotIn("malformed-header.sh", by_name)
        self.assertEqual(by_name["well-formed-a.sh"]["verdict"], "stays-sh")
        self.assertEqual(by_name["well-formed-b.sh"]["verdict"], "convert")
