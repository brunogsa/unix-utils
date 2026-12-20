import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
run_python_cli = importlib.import_module("python_cli").run_python_cli

SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
SCRIPT = CHECKOUT_SCRIPTS / "get-unplanned-tests.py"

GIT_IDENTITY_ENV = {
    "GIT_AUTHOR_NAME": "Fixture Author",
    "GIT_AUTHOR_EMAIL": "fixture@example.com",
    "GIT_COMMITTER_NAME": "Fixture Author",
    "GIT_COMMITTER_EMAIL": "fixture@example.com",
}

GATE_TRAILER = "Gate: changed-line coverage"

PLAN_BODY = """# Plan

## Testable Acceptance Criteria

### UTAC-1: Csv files import and export
<details>
<summary>Scenario</summary>

- **Given** a csv file
- **When** it is imported or exported
- **Then** its rows are read and written

</details>

**Automated tests**

- `tests/csv-import.test.ts`
  - `it("parses a quoted field"); // T1`
  - `it("sums a column"); // T1`

- `tests/csv-export.test.ts`
  - `it("handles a trailing newline"); // T2`

<details>
<summary>Proofs</summary>

- Test output from the importer and exporter.
  - **Planned Evidence Score** - 4/7. Run the importer and exporter on a file.
  - **Required Score for category 'Harness, skills & docs'** - 2/7.

</details>

# Appendix

## Task Breakdown

### 1. Import csv

### 2. Export csv
"""


def _git(repo, *args):
    return subprocess.run(
        ["git", "-c", "maintenance.auto=false", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, **GIT_IDENTITY_ENV},
    ).stdout.strip()


def _write(repo, relative_path, content):
    path = repo / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _it_lines_at(first_line, *titles):
    """Return file content whose i-th title's it() line sits at
    first_line + 2*i, padded with comment filler above."""
    lines = ["// filler"] * (first_line - 1)
    for index, title in enumerate(titles):
        if index:
            lines.append("// filler")
        lines.append(f'it("{title}", () => {{}});')
    return "\n".join(lines) + "\n"


def _commit(repo, subject, trailer=None):
    message = subject if trailer is None else f"{subject}\n\n{trailer}"
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


def _init_repo(tmp_path, base_files=None):
    """Create tmp_path/"repo", commit a baseline (the plan
    outside the repo stays untracked) and return (repo, base
    SHA the branch diffs against)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "--template=", "-q")
    _write(repo, "README.md", "fixture\n")
    for relative_path, content in (base_files or {}).items():
        _write(repo, relative_path, content)
    _commit(repo, "chore: baseline")
    return repo, _git(repo, "rev-parse", "HEAD")


def _run(repo, plan, base, *args):
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(plan), "--base", base, *args],
        check=False,
        capture_output=True,
        text=True,
        cwd=repo,
    )


@pytest.fixture(scope="module")
def seed_repo(tmp_path_factory):
    return _init_repo(tmp_path_factory.mktemp("unplanned-seed"))


@pytest.fixture
def init_repo(tmp_path, seed_repo):
    def build(base_files=None):
        if base_files:
            return _init_repo(tmp_path, base_files)
        source, base = seed_repo
        repo = tmp_path / "repo"
        shutil.copytree(source, repo)
        return repo, base

    return build


def _plan(tmp_path, body=PLAN_BODY):
    plan = tmp_path / "plan_fixture.md"
    plan.write_text(body, encoding="utf-8")
    return plan


def _listed(repo, plan, base):
    completed = run_python_cli(SCRIPT, plan, "--base", base, cwd=repo)
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout)


@pytest.fixture
def unplanned_tests():
    spec = importlib.util.spec_from_file_location("get-unplanned-tests", SCRIPTS / SCRIPT.name)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_reads_planned_titles_through_the_plan_reader(tmp_path, unplanned_tests):
    assert unplanned_tests.read_planned_titles(str(_plan(tmp_path))) == {
        "parses a quoted field",
        "sums a column",
        "handles a trailing newline",
    }


def test_help_explains_where_planned_test_titles_come_from(unplanned_tests, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--help"])

    with pytest.raises(SystemExit) as exit_info:
        unplanned_tests.main()

    assert exit_info.value.code == 0
    help_output = " ".join(capsys.readouterr().out.split())
    assert "List tests the branch adds that match no planned title in the plan's criterion Automated tests trees." in help_output


def test_lists_new_tests_across_hunks_and_skips_reworded_declarations(unplanned_tests):
    patch = """\
diff --git a/tests/rows.test.ts b/tests/rows.test.ts
--- a/tests/rows.test.ts
+++ b/tests/rows.test.ts
@@ -9,2 +9,3 @@
-it("parses a valid row");
+it("parses a valid row", () => {});
 // unchanged context
+it("rejects a blank row");
@@ -25,0 +27 @@
+it("trims the header");
diff --git a/tests/deleted.test.ts b/tests/deleted.test.ts
--- a/tests/deleted.test.ts
+++ /dev/null
@@ -1 +0,0 @@
-it("scans the old format");
diff --git a/tests/other dir/read.test.ts b/tests/other dir/read.test.ts
--- a/tests/other dir/read.test.ts
+++ b/tests/other dir/read.test.ts\t
@@ -1 +1,2 @@
 // unchanged context
+it("reads a record");
"""

    assert unplanned_tests.list_added_tests(patch) == [
        ("tests/rows.test.ts", 11, "rejects a blank row"),
        ("tests/rows.test.ts", 27, "trims the header"),
        ("tests/other dir/read.test.ts", 2, "reads a record"),
    ]


class TestUnplannedTests:
    def test_should_use_prepared_diff_and_a_pinned_reviewed_commit(self, tmp_path, init_repo):
        path = "tests/parse.test.ts"
        before = 'it("keeps the header");\n// fixture\n'
        repo, base = init_repo({path: before})
        _write(repo, path, before + 'it("rejects empty rows");\n')
        _commit(repo, "test: reject empty rows", GATE_TRAILER)
        reviewed = _git(repo, "rev-parse", "HEAD")
        patch = tmp_path / "reviewed.patch"
        patch.write_text(_git(repo, "diff", base, reviewed) + "\n")
        _write(repo, path, before + 'it("handles a different change");\n')
        _commit(repo, "test: change checkout after preparation")

        completed = _run(
            repo, _plan(tmp_path), base, "--reviewed", reviewed, "--diff", str(patch)
        )

        assert completed.returncode == 0, completed.stderr
        assert json.loads(completed.stdout) == [
            {"path": path, "line": 3, "title": "rejects empty rows", "gate": "changed-line coverage"}
        ]

    def test_should_list_added_tests_matching_no_planned_title_by_path_line_and_title(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo()
        _write(
            repo,
            "tests/parse.test.ts",
            _it_lines_at(38, "parses a quoted field")
            + _it_lines_at(1, "rejects an empty row"),
        )
        _write(
            repo,
            "tests/format.test.ts",
            _it_lines_at(12, "formats zero"),
        )
        _commit(repo, "feat: add csv tests")

        listed = _listed(repo, _plan(tmp_path), base)

        found = {(row["path"], row["line"], row["title"]) for row in listed}
        assert found == {
            ("tests/parse.test.ts", 39, "rejects an empty row"),
            ("tests/format.test.ts", 12, "formats zero"),
        }

    def test_should_name_the_gate_from_the_adding_commits_trailer_else_gate_unknown(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo()
        _write(
            repo,
            "tests/parse.test.ts",
            _it_lines_at(40, "rejects an empty row"),
        )
        _commit(repo, "test: reject empty rows", GATE_TRAILER)
        _write(
            repo,
            "tests/format.test.ts",
            _it_lines_at(12, "formats zero"),
        )
        _commit(repo, "test: format zero")

        listed = _listed(repo, _plan(tmp_path), base)

        gate_by_title = {row["title"]: row["gate"] for row in listed}
        assert gate_by_title == {
            "rejects an empty row": "changed-line coverage",
            "formats zero": "gate unknown",
        }

    def test_should_skip_base_ref_tests_and_tests_matching_a_planned_title_outside_the_narrowed_tasks(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo(
            {"tests/legacy.test.ts": _it_lines_at(3, "keeps legacy rows")},
        )
        _write(
            repo,
            "tests/legacy.test.ts",
            _it_lines_at(3, "keeps legacy rows")
            + _it_lines_at(1, "rejects an empty row"),
        )
        _write(
            repo,
            "tests/export.test.ts",
            _it_lines_at(7, "handles a trailing newline"),
        )
        _commit(repo, "test: more csv tests")

        listed = _listed(repo, _plan(tmp_path), base)

        assert [row["title"] for row in listed] == ["rejects an empty row"]

    def test_should_emit_nothing_when_every_added_test_matches_a_planned_title(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo()
        _write(
            repo,
            "tests/parse.test.ts",
            _it_lines_at(5, "parses a quoted field", "sums a column"),
        )
        _write(
            repo,
            "tests/export.test.ts",
            _it_lines_at(9, "handles a trailing newline"),
        )
        _commit(repo, "test: csv tests the plan names", GATE_TRAILER)

        listed = _listed(repo, _plan(tmp_path), base)

        assert listed == []

    def test_should_ignore_it_calls_inside_string_literals_of_a_python_test_file(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo()
        _write(
            repo,
            "tests/test_fixtures.py",
            "FIXTURE = 'it(\"rejects an empty row\", () => {});'\n"
            "\n"
            "def test_should_reject_an_empty_row():\n"
            "    assert FIXTURE\n",
        )
        _commit(repo, "test: python fixture holding js text")

        listed = _listed(repo, _plan(tmp_path), base)

        assert [row["title"] for row in listed] == [
            "test_should_reject_an_empty_row"
        ]

    def test_should_match_a_planned_title_with_an_apostrophe_to_a_python_name_without_it(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo()
        _write(
            repo,
            "tests/test_gate.py",
            "def test_should_name_the_gate_from_the_adding_commits_trailer():\n"
            "    pass\n",
        )
        _commit(repo, "test: gate naming")
        plan = _plan(
            tmp_path,
            """# Plan

## Testable Acceptance Criteria

### UTAC-1: Gates are named
<details>
<summary>Scenario</summary>

- **Given** a trailer on the adding revision
- **When** the tool runs
- **Then** it names the gate

</details>

**Automated tests**

- `tests/gate.test.ts`
  - `it("should name the gate from the adding commit's trailer"); // T1`

<details>
<summary>Proofs</summary>

- Test output from the tool running on a repository.
  - **Planned Evidence Score** - 4/7. Run the tool on a repository.
  - **Required Score for category 'Harness, skills & docs'** - 2/7.

</details>

# Appendix

## Task Breakdown

### 1. Name the gate
""",
        )

        listed = _listed(repo, plan, base)

        assert listed == []

    def test_should_not_list_a_test_the_base_branch_deleted_after_the_fork(
        self, tmp_path, init_repo
    ):
        repo, _ = init_repo(
            {"tests/legacy.test.ts": _it_lines_at(3, "keeps legacy rows")},
        )
        _git(repo, "branch", "feature")
        _git(repo, "rm", "-q", "tests/legacy.test.ts")
        _commit(repo, "test: base drops the legacy test")
        base = _git(repo, "rev-parse", "HEAD")
        _git(repo, "checkout", "-q", "feature")
        _write(repo, "README.md", "fixture, edited on the branch\n")
        _commit(repo, "docs: edit readme")

        listed = _listed(repo, _plan(tmp_path), base)

        assert listed == []

    def test_should_not_list_tests_of_a_renamed_test_file_that_gains_no_new_test(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo(
            {"tests/legacy.test.ts": _it_lines_at(3, "keeps legacy rows")},
        )
        _git(repo, "mv", "tests/legacy.test.ts", "tests/archive.test.ts")
        _commit(repo, "refactor: rename the legacy test file")

        listed = _listed(repo, _plan(tmp_path), base)

        assert listed == []

    def test_should_list_an_unplanned_test_when_git_is_configured_to_omit_diff_path_prefixes(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo()
        _git(repo, "config", "diff.noprefix", "true")
        _write(
            repo,
            "tests/parse.test.ts",
            _it_lines_at(4, "rejects an empty row"),
        )
        _commit(repo, "test: reject empty rows")

        listed = _listed(repo, _plan(tmp_path), base)

        assert [(row["path"], row["line"]) for row in listed] == [
            ("tests/parse.test.ts", 4)
        ]

    def test_should_list_an_unplanned_test_in_a_file_whose_directory_name_holds_a_space(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo()
        _write(
            repo,
            "my dir/parse.test.ts",
            _it_lines_at(4, "rejects an empty row"),
        )
        _commit(repo, "test: reject empty rows")

        listed = _listed(repo, _plan(tmp_path), base)

        assert [(row["path"], row["line"]) for row in listed] == [
            ("my dir/parse.test.ts", 4)
        ]

    def test_should_not_list_an_existing_test_whose_declaration_line_was_edited(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo(
            {
                "tests/test_rows.py": "def test_should_reject_an_empty_row(self):\n"
                "    pass\n"
            },
        )
        _write(
            repo,
            "tests/test_rows.py",
            "def test_should_reject_an_empty_row(self, tmp_path):\n"
            "    pass\n",
        )
        _commit(repo, "test: give the row test a temp directory")

        listed = _listed(repo, _plan(tmp_path), base)

        assert listed == []

    def test_should_name_the_gate_of_the_commit_that_added_a_test_not_a_later_edit(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo()
        _write(
            repo,
            "tests/parse.test.ts",
            'it("rejects an empty row", () => {});\n',
        )
        _commit(repo, "test: reject empty rows", GATE_TRAILER)
        _write(
            repo,
            "tests/parse.test.ts",
            'it("rejects an empty row", () => { run(); });\n',
        )
        _commit(repo, "test: run the parser", "Gate: metrics")

        listed = _listed(repo, _plan(tmp_path), base)

        assert [(row["title"], row["gate"]) for row in listed] == [
            ("rejects an empty row", "changed-line coverage")
        ]

    def test_should_not_list_a_regex_test_method_call_as_a_test_declaration(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo()
        _write(
            repo,
            "src/matcher.js",
            'const startsWithA = /^a/.test("abc");\n',
        )
        _commit(repo, "feat: match a leading letter")

        listed = _listed(repo, _plan(tmp_path), base)

        assert listed == []

    def test_should_list_tests_declared_through_only_skip_and_each_modifiers(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo()
        _write(
            repo,
            "tests/modifiers.test.js",
            'it.only("focuses a row", () => {});\n'
            'test.skip("skips a row", () => {});\n'
            'it.each([1])("each %s", () => {});\n',
        )
        _commit(repo, "test: add modifier forms")

        listed = _listed(repo, _plan(tmp_path), base)

        assert {row["title"] for row in listed} == {
            "focuses a row",
            "skips a row",
            "each %s",
        }

    def test_should_list_an_added_test_whose_line_holds_a_latin_1_byte(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo()
        legacy_file = repo / "tests" / "legacy.test.ts"
        legacy_file.parent.mkdir()
        legacy_file.write_bytes(b'it("caf\xe9 au lait", () => {});\n')
        _commit(repo, "test: add a Latin-1 encoded test")

        completed = _run(repo, _plan(tmp_path), base)

        assert completed.returncode == 0, completed.stderr
        assert [row["path"] for row in json.loads(completed.stdout)] == [
            "tests/legacy.test.ts"
        ]


class TestUnresolvableInputsExitTwo:
    def test_should_exit_2_naming_the_base_ref_on_stderr_when_the_base_ref_does_not_resolve(
        self, tmp_path, init_repo
    ):
        repo, _ = init_repo()

        completed = _run(repo, _plan(tmp_path), "no-such-branch-2026")

        assert completed.returncode == 2
        assert "no-such-branch-2026" in completed.stderr
        assert completed.stdout == ""

    def test_should_exit_2_with_empty_stdout_when_the_plan_names_no_test_titles(
        self, tmp_path, init_repo
    ):
        repo, base = init_repo()
        plan = _plan(tmp_path, "# Plan\n\n## Tasks\n\n- build it\n")

        completed = run_python_cli(SCRIPT, plan, "--base", base, cwd=repo)

        assert completed.returncode == 2
        assert completed.stdout == ""
