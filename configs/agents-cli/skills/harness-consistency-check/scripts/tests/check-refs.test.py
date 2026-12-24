import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest


SCRIPTS = Path(__file__).resolve().parents[1]
CHECKER = SCRIPTS / "check-refs.py"
sys.path.insert(0, str(SCRIPTS.parents[2] / "scripts" / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli
JIRA_SKILL = SCRIPTS.parents[1] / "jira-cli" / "SKILL.md"
EM_DASH_HEADING = (
    "# Target\n## Counting conventions \u2014 markers for deterministic"
    " measurement\nBody.\n"
)


@pytest.fixture
def workspace(tmp_path):
    docs = tmp_path / "docs"
    home = tmp_path / "home"
    docs.mkdir()
    home.mkdir()
    return docs, home


@pytest.fixture
def run_checker(workspace):
    _, home = workspace

    def run(*args):
        env = {"PATH": os.defpath, "HOME": str(home), "LC_ALL": "C"}
        result = run_python_cli(CHECKER, *args, env=env)
        return subprocess.CompletedProcess(
            result.args, result.returncode,
            result.stdout.encode("utf-8"), result.stderr.encode("utf-8"),
        )

    return run


@pytest.fixture
def run_checker_process(tmp_path, workspace):
    interpreter_directory = tmp_path / "python-bin"
    interpreter_directory.mkdir()
    (interpreter_directory / "python3").symlink_to(sys.executable)
    cli_path = os.pathsep.join((str(interpreter_directory), os.defpath))
    _, home = workspace

    def run(*args):
        return subprocess.run(
            [CHECKER, *args],
            env={"PATH": cli_path, "HOME": str(home), "LC_ALL": "C"},
            capture_output=True,
            check=False,
            timeout=10,
        )

    return run


def write_tree(root, files, directories=()):
    for directory in directories:
        (root / directory).mkdir(parents=True, exist_ok=True)
    for relative_path, content in files.items():
        path = root / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8"))


def assert_result(result, status, stdout, stderr=""):
    assert (result.returncode, result.stdout, result.stderr) == (
        status,
        stdout.encode("utf-8"),
        stderr.encode("utf-8"),
    )


@pytest.mark.parametrize(
    ("files", "directories", "source"),
    [
        pytest.param(
            {"target.md": "# Target\nBody.\n",
             "source.md": "See [target](target.md) for details.\n"},
            (), "source.md", id="link-whose-target-file-exists"),
        pytest.param(
            {"references/foo.md": "# Foo\nBody.\n",
             "source.md": "See [`references/foo.md`](references/foo.md)"
                          " for details.\n"},
            (), "source.md", id="link-with-code-span-label-whose-target-exists"),
        pytest.param(
            {"source.md": "The convention names `assets/flowchart.md` as the"
                          " required filename.\n"},
            (), "source.md", id="bare-code-span-path-is-prose-not-a-ref"),
        pytest.param(
            {"target.md": "# Target\n## Some Heading\nBody.\n",
             "source.md": "See [target](target.md#some-heading) for details.\n"},
            (), "source.md", id="anchor-matches-a-heading-in-the-target"),
        pytest.param(
            {"plan.md": '<a id="dtac-1"></a>\n\n##### DTAC-1: When a task runs\n',
             "source.md": "See [delivery criterion](plan.md#dtac-1).\n"},
            (), "source.md", id="explicit-anchor-is-independent-of-the-heading"),
        pytest.param(
            {"skill-b/shared.md": "# Shared\nBody.\n",
             "skill-a/source.md": "See [shared](../skill-b/shared.md)"
                                  " for details.\n"},
            (), "skill-a/source.md",
            id="parent-directory-path-resolves-from-the-source-directory"),
        pytest.param(
            {"source.md": "See the shared `scripts/` entry for details.\n"},
            ("scripts",), "source.md",
            id="trailing-slash-directory-mention-is-not-a-ref"),
        pytest.param(
            {"target.md": EM_DASH_HEADING,
             "source.md": "See [target](target.md#counting-conventions--markers"
                          "-for-deterministic-measurement) for details.\n"},
            (), "source.md",
            id="anchor-keeps-one-hyphen-per-space-around-a-stripped-em-dash"),
        pytest.param(
            {"target.md": "# Target\n## Dupe\nBody one.\n## Dupe\nBody two.\n",
             "source.md": "See [target](target.md#dupe-1) for details.\n"},
            (), "source.md",
            id="anchor-suffix-1-matches-the-second-duplicate-heading"),
        pytest.param(
            {"source.md": "Run `/implement` to start the batch.\n"},
            (), "source.md", id="slash-command-mention-is-not-a-ref"),
        pytest.param(
            {"source.md": "See [references](references) for details.\n"},
            ("references",), "source.md",
            id="link-to-an-existing-directory-without-a-trailing-slash"),
        pytest.param(
            {"source.md": "Example usage:\n```markdown\nSee [target]"
                          "(does-not-exist.md) for details.\n```\n"
                          "End of example.\n"},
            (), "source.md", id="link-inside-a-fenced-block-is-an-example"),
        pytest.param(
            {"skill-b/references/thing.md": "# Thing\n",
             "skill-a/source.md": "See [`skill-b/references/thing.md`]"
                                  "(../skill-b/references/thing.md)"
                                  " for details.\n"},
            (), "skill-a/source.md",
            id="code-span-path-in-a-link-label-is-not-its-own-ref"),
        pytest.param(
            {"source.md": "Supported inline syntax: `**bold**` and"
                          " `[text](missing-file.md)`.\n"},
            (), "source.md", id="link-shown-inside-an-inline-code-span"),
        pytest.param(
            {"source.md": "Inline `**bold**` / `` `code` `` /"
                          " `[text](url-missing.md)` all work.\n"},
            (), "source.md",
            id="link-inside-a-span-next-to-a-double-backtick-span"),
        pytest.param(
            {"source.md": "Write ``[text](double-missing.md)`` to show it.\n"},
            (), "source.md", id="link-inside-a-double-backtick-span"),
        pytest.param(
            {"source.md": "Falls back from `origin/HEAD` to local main.\n"
                          "Diff against `origin/main` before you touch"
                          " anything.\n"},
            (), "source.md", id="remote-tracking-ref-mentions-in-code-spans"),
        pytest.param(
            {"source.md": "PR-2 \u2014 branch `feat/parser/pr2` \u2014"
                          " 4 commits to review.\n"},
            (), "source.md", id="branch-name-mention-in-a-code-span"),
        pytest.param(
            {"source.md": "Why no variant: a dropped section is invisible,"
                          " where an `N/A` line shows the author ruled it"
                          " out.\n"},
            (), "source.md", id="na-abbreviation-in-a-code-span"),
        pytest.param(
            {"source.md": "See [site](https://example.com/missing.md) and"
                          " [section](#local-heading).\n"},
            (), "source.md", id="url-and-in-page-anchor-are-not-file-refs"),
        pytest.param(
            {"source.md": "Prose [like this](words with spaces).\n"},
            (), "source.md", id="destination-outside-the-path-alphabet"),
    ],
)
def test_passes_a_file_whose_every_ref_resolves_or_is_no_ref(
        run_checker, workspace, files, directories, source):
    docs, _ = workspace
    write_tree(docs, files, directories)

    assert_result(run_checker(str(docs / source)), 0, "")


@pytest.mark.parametrize(
    ("files", "source", "broken"),
    [
        pytest.param(
            {"source.md": "Falls back to [the remote default](origin/HEAD)"
                          " when unset.\n"},
            "source.md", ["1 -> origin/HEAD"],
            id="git-remote-branch-name-as-a-link-target"),
        pytest.param(
            {"source.md": "Marked [not applicable](N/A) by the author.\n"},
            "source.md", ["1 -> N/A"], id="na-abbreviation-as-a-link-target"),
        pytest.param(
            {"source.md": "See [one](missing-one.md).\n"
                          "See [two](missing-two.md).\n"},
            "source.md", ["1 -> missing-one.md", "2 -> missing-two.md"],
            id="every-broken-ref-with-its-own-line"),
        pytest.param(
            {"source.md": "See [ghost](does-not-exist.md) for details.\n"},
            "source.md", ["1 -> does-not-exist.md"],
            id="target-file-does-not-exist"),
        pytest.param(
            {"target.md": "# Target\n## Some Heading\nBody.\n",
             "source.md": "See [target](target.md#missing-heading)"
                          " for details.\n"},
            "source.md", ["1 -> target.md#missing-heading"],
            id="anchor-missing-from-an-existing-target"),
        pytest.param(
            {"target.md": "# Target\nReal content.\n```bash\n"
                          "# Usage: some comment\n```\nMore body.\n",
             "source.md": "See [target](target.md#usage-some-comment)"
                          " for details.\n"},
            "source.md", ["1 -> target.md#usage-some-comment"],
            id="anchor-matching-only-a-comment-inside-a-fence"),
        pytest.param(
            {"plan.md": '~~~~markdown\n```\n<a id="dtac-1"></a>\n```\n~~~~\n'
                        '`<a id="dtac-1"></a>`\n<a id="dtac-10"></a>\n',
             "source.md": "See [delivery criterion](plan.md#dtac-1).\n"},
            "source.md", ["1 -> plan.md#dtac-1"],
            id="examples-and-partial-ids-cannot-satisfy-an-anchor"),
        pytest.param(
            {"skill-a/source.md": "See [`skill-b/thing.md`]"
                                  "(../skill-b/thing.md) for details.\n",
             "skill-b/other.md": "# Other\n"},
            "skill-a/source.md", ["1 -> ../skill-b/thing.md"],
            id="only-the-target-of-a-code-span-labelled-link"),
        pytest.param(
            {"source.md": "Shown `[text](example-missing.md)` but real"
                          " [doc](real-missing.md).\n"},
            "source.md", ["1 -> real-missing.md"],
            id="real-link-beside-a-link-shown-in-a-code-span"),
        pytest.param(
            {"source.md": "A stray ` tick then [doc](odd-missing.md) here.\n"},
            "source.md", ["1 -> odd-missing.md"],
            id="link-after-an-unpaired-backtick"),
        pytest.param(
            {"source.md": "Diff against `origin/main` before you touch"
                          " anything.\nSee [guide](references/does-not-exist"
                          ".md) for details.\n"},
            "source.md", ["2 -> references/does-not-exist.md"],
            id="broken-link-beside-a-git-ref-mention-in-a-code-span"),
        pytest.param(
            {"source.md": "Last [doc](no-newline-missing.md)"},
            "source.md", ["1 -> no-newline-missing.md"],
            id="last-line-without-a-trailing-newline"),
        pytest.param(
            {"guide.markdown": "See [doc](markdown-missing.md).\n"},
            "guide.markdown", ["1 -> markdown-missing.md"],
            id="file-with-the-markdown-extension"),
    ],
)
def test_reports_each_broken_ref_as_file_line_and_target(
        run_checker, workspace, files, source, broken):
    docs, _ = workspace
    write_tree(docs, files)
    path = docs / source

    expected = "".join(f"{path}:{entry}\n" for entry in broken)
    assert_result(run_checker(str(path)), 1, expected)


class TestInlineCodeKeepsLinkBoundaries:
    def test_passes_a_bracket_code_span_and_parenthesized_path_as_three_tokens(
            self, run_checker, workspace):
        docs, _ = workspace
        write_tree(docs, {"probe-gap.md": "[guide]`example`(missing-target.md)\n"})

        assert_result(run_checker(str(docs / "probe-gap.md")), 0, "")

    def test_passes_a_destination_with_a_code_span_outside_the_path_alphabet(
            self, run_checker, workspace):
        docs, _ = workspace
        write_tree(docs, {"probe-target-gap.md": "[x](left`code`right.md)\n"})

        assert_result(run_checker(str(docs / "probe-target-gap.md")), 0, "")

    def test_reports_a_real_link_between_escaped_literal_backticks(
            self, run_checker, workspace):
        docs, _ = workspace
        write_tree(docs, {"probe-escaped-ticks.md":
                          "\\` before [x](missing-real-target.md) after \\`\n"})
        path = docs / "probe-escaped-ticks.md"

        assert_result(run_checker(str(path)), 1,
                      f"{path}:1 -> missing-real-target.md\n")

    def test_reports_only_the_code_labelled_link_beside_a_sample_in_a_span(
            self, run_checker, workspace):
        docs, _ = workspace
        write_tree(docs, {"probe-real-link.md":
                          "[`guide`](missing-real-target.md) and"
                          " `[example](missing-example.md)`.\n"})
        path = docs / "probe-real-link.md"

        assert_result(run_checker(str(path)), 1,
                      f"{path}:1 -> missing-real-target.md\n")


class TestDestinationShapes:
    def test_reports_an_absolute_path_under_a_real_top_level_directory(
            self, run_checker, workspace):
        docs, _ = workspace
        missing = docs / "absolute-missing.md"
        write_tree(docs, {"source.md": f"See [doc]({missing}).\n"})
        path = docs / "source.md"

        assert_result(run_checker(str(path)), 1, f"{path}:1 -> {missing}\n")

    def test_passes_an_absolute_path_whose_first_segment_is_no_directory(
            self, run_checker, workspace):
        docs, _ = workspace
        write_tree(docs, {"source.md": "Run [the batch](/implement-batch).\n"})

        assert_result(run_checker(str(docs / "source.md")), 0, "")

    def test_passes_a_home_relative_path_that_exists_under_home(
            self, run_checker_process, workspace):
        docs, home = workspace
        write_tree(home, {"notes/guide.md": "# Guide\n"})
        write_tree(docs, {"source.md": "See [guide](~/notes/guide.md).\n"})

        assert_result(run_checker_process(str(docs / "source.md")), 0, "")

    def test_reports_a_home_relative_path_missing_under_home(
            self, run_checker_process, workspace):
        docs, _ = workspace
        write_tree(docs, {"source.md": "See [guide](~/notes/missing.md).\n"})
        path = docs / "source.md"

        assert_result(run_checker_process(str(path)), 1,
                      f"{path}:1 -> ~/notes/missing.md\n")


class TestArguments:
    def test_skips_a_non_markdown_file_and_still_scans_the_markdown_one(
            self, run_checker, workspace):
        docs, _ = workspace
        write_tree(docs, {
            "example.sh": "fixture='[example](missing-fixture.md)'\n",
            "source.md": "[guide [with details]](missing-guide.md)\n",
        })
        path = docs / "source.md"

        assert_result(run_checker(str(docs / "example.sh"), str(path)), 1,
                      f"{path}:1 -> missing-guide.md\n")

    def test_lists_broken_refs_in_argument_order_across_files(
            self, run_checker_process, workspace):
        docs, _ = workspace
        write_tree(docs, {"b.md": "[b](missing-b.md)\n",
                          "a.md": "[a](missing-a.md)\n"})

        assert_result(
            run_checker_process(str(docs / "b.md"), str(docs / "a.md")), 1,
            f"{docs}/b.md:1 -> missing-b.md\n{docs}/a.md:1 -> missing-a.md\n")

    def test_rejects_a_missing_file_before_scanning_any_other_file(
            self, run_checker_process, workspace):
        docs, _ = workspace
        write_tree(docs, {"source.md": "[doc](missing.md)\n"})
        missing = docs / "absent.md"

        assert_result(run_checker_process(str(docs / "source.md"), str(missing)), 1,
                      "", f"ERROR: file not found: {missing}\n")

    @pytest.mark.parametrize("flag", ["--help", "-h"])
    def test_prints_usage_to_stdout_for_a_help_flag(self, run_checker_process, flag):
        result = run_checker_process(flag)

        assert (result.returncode, result.stderr) == (0, b"")
        assert result.stdout.startswith(b"check-refs.py - ")
        assert b"Usage:\n  check-refs.py <file> [file...]\n" in result.stdout

    def test_rejects_no_files_with_the_error_then_usage_on_stderr(
            self, run_checker_process):
        usage = run_checker_process("--help").stdout.decode("utf-8")

        assert_result(run_checker_process(), 1, "", f"ERROR: no files given\n{usage}")


def test_reports_zero_broken_refs_against_the_real_jira_cli_skill_file(
        run_checker_process):
    assert_result(run_checker_process(str(JIRA_SKILL)), 0, "")
