import importlib.util
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import plan_tasks_cli_support as support

LEGACY_LIST_WITH_FENCED_HEADING = """\
1. **PR-1** - Naming and validators. Tasks: 1, 2. Depends on: none.

Each later PR could also be written as its own heading:
```
### PR-9. Example heading shown as sample markup
```

2. **PR-2** - Core loop. Tasks: 3. Depends on: PR-1. Branch: `feat-core/pr2`."""


def write_plan(tmp_path, name, body):
    return support.write_plan(tmp_path, name, "PR Breakdown", body)


def write_raw(tmp_path, name, text):
    path = tmp_path / f"{name}.md"
    path.write_text(text, encoding="utf-8")
    return path


def run_script(tmp_path, *args):
    return support.run_cli_in_process(tmp_path, "parse-pr-breakdown.py", *args)


def run_reader(tmp_path, plan_path):
    return support.run_cli(tmp_path, "../read-plan-tasks.py", "pr-breakdown", plan_path)


def rows(result):
    return result.stdout.rstrip("\n")


@pytest.fixture
def pr_breakdown_module(monkeypatch):
    spec = importlib.util.spec_from_file_location(
        "parse-pr-breakdown", support.SCRIPTS_DIR / "parse-pr-breakdown.py"
    )
    return support.load_cli_module(spec, monkeypatch)


@pytest.fixture
def parse_pr_breakdown(pr_breakdown_module):
    return pr_breakdown_module.main


def test_should_return_empty_lists_when_the_plan_has_no_pr_breakdown(tmp_path, pr_breakdown_module):
    plan = write_raw(tmp_path, "no-pr-section", "# Plan\n\n## Other Section\n")

    breakdown = pr_breakdown_module.read_pr_breakdown(plan)

    assert breakdown.is_trivial
    assert (breakdown.significant_lines, breakdown.entries, breakdown.labeled_rows) == ([], [], [])


def test_should_exit_quietly_for_a_single_pr_plan(tmp_path, parse_pr_breakdown, capsys):
    plan = write_plan(tmp_path, "single-pr", "Single PR.")

    assert parse_pr_breakdown([str(plan)]) == 1
    assert capsys.readouterr() == ("", "")


def test_should_return_the_pr_label_and_physical_heading_line(tmp_path, pr_breakdown_module):
    plan = write_raw(tmp_path, "numbered-pr-heading", "# Plan\n\n## PR Breakdown\n### PR-1\n")

    breakdown = pr_breakdown_module.read_pr_breakdown(plan)

    assert breakdown.labeled_rows == [(4, "### PR-1", "PR-1")]


def test_should_show_the_dispatcher_and_standalone_invocations_in_help(parse_pr_breakdown, capsys):
    assert parse_pr_breakdown(["--help"]) == 0
    output = capsys.readouterr()
    assert "read-plan-tasks.py pr-breakdown <plan-file>" in output.out
    assert "parse-pr-breakdown.py <plan-file>" in output.out
    assert output.err == ""


class TestNumberedList:
    def test_should_emit_one_tsv_line_per_pr_entry_for_a_normal_multi_pr_plan(self, tmp_path):
        plan = write_plan(tmp_path, "happy-multi-pr", """\
1. **PR-1** - Naming and validators. Tasks: 1, 2, 3. Depends on: none.
2. **PR-2** - Worktree hygiene. Tasks: 4. Depends on: none.
3. **PR-3** - Core loop. Tasks: 5, 6, 7. Depends on: PR-1, PR-2.""")

        result = support.run_cli(tmp_path, "parse-pr-breakdown.py", plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t1, 2, 3\t\t\nPR-2\t4\t\t\nPR-3\t5, 6, 7\tPR-1,PR-2\t"

    def test_should_emit_an_empty_deps_field_for_a_pr_with_no_dependencies(self, tmp_path):
        plan = write_plan(
            tmp_path,
            "corner-no-deps",
            "1. **PR-1** - Naming and validators. Tasks: 1. Depends on: none.",
        )

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t1\t\t"

    def test_should_emit_every_dependency_for_a_pr_with_a_diamond_dependency(self, tmp_path):
        plan = write_plan(tmp_path, "corner-diamond", """\
1. **PR-1** - First slice. Tasks: 1. Depends on: none.
2. **PR-2** - Second slice. Tasks: 2. Depends on: none.
3. **PR-3** - Diamond merge. Tasks: 3. Depends on: PR-1, PR-2.""")

        result = run_script(tmp_path, plan)
        diamond = [line for line in rows(result).split("\n") if line.split("\t")[0] == "PR-3"]

        assert result.returncode == 0
        assert diamond[:1] == ["PR-3\t3\tPR-1,PR-2\t"]

    def test_should_emit_the_branch_of_a_pushed_pr_and_an_empty_branch_for_an_unpushed_one(self, tmp_path):
        plan = write_plan(tmp_path, "happy-branch-clause", """\
1. **[Done] PR-1** - Naming and validators. Tasks: 1. Depends on: none. Branch: `feat-naming/pr1`.
2. **PR-2** - Core loop. Tasks: 2. Depends on: PR-1.""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t1\t\tfeat-naming/pr1\nPR-2\t2\tPR-1\t"

    def test_should_keep_a_branch_name_containing_periods_intact(self, tmp_path):
        plan = write_plan(
            tmp_path,
            "corner-branch-with-periods",
            "1. **[Done] PR-1** - Release cut. Tasks: 1. Depends on: none. Branch: `release/1.2.3`.",
        )

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t1\t\trelease/1.2.3"

    def test_should_parse_a_pr_entry_with_no_tasks_or_depends_clauses(self, tmp_path):
        plan = write_plan(tmp_path, "pr-with-minimal-format", "1. **PR-1** - A simple PR.")

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t\t\t"

    def test_should_read_a_legacy_one_line_entry_whose_clauses_wrap_to_the_next_line(self, tmp_path):
        plan = write_plan(tmp_path, "corner-legacy-wrapped-entry", """\
1. **PR-1** - Decision tooling, grouped so the riskiest conversion lands first.
Tasks: 3, 4, 10. Depends on: PR-2.""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t3, 4, 10\tPR-2\t"


class TestHeadingPerPr:
    def test_should_emit_one_tsv_line_per_pr_with_every_field_on_its_own_line(
        self, tmp_path, parse_pr_breakdown, capsysbinary
    ):
        plan = write_plan(tmp_path, "happy-heading-grammar", """\
### PR-1. Naming and validators

**Tasks**: 1, 2, 3

**Depends on**: none

### PR-2. [Done] Core loop

**Tasks**: 4

**Depends on**: PR-1

**Branch**: `feat-core/pr2`""")

        assert parse_pr_breakdown([str(plan)]) == 0
        assert capsysbinary.readouterr().out.rstrip(b"\n") == b"PR-1\t1, 2, 3\t\t\nPR-2\t4\tPR-1\tfeat-core/pr2"

    def test_should_print_task_numbers_for_an_entry_that_lists_shortcut_links(
        self, tmp_path, parse_pr_breakdown, capsysbinary
    ):
        plan = write_plan(tmp_path, "happy-shortcut-links", """\
### PR-1. Naming and validators

**Tasks**: [Task 1], [Task 2]

**Depends on**: none""")

        assert parse_pr_breakdown([str(plan)]) == 0
        assert capsysbinary.readouterr().out.rstrip(b"\n") == b"PR-1\t1, 2\t\t"

        result = run_reader(tmp_path, plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t1, 2\t\t"

    def test_should_ignore_a_bolded_pr_label_and_the_dependency_named_in_an_entrys_prose(self, tmp_path):
        plan = write_plan(tmp_path, "corner-bolded-pr-in-prose", """\
### PR-1. Naming and validators

**Tasks**: 1

**Depends on**: none

Sequenced ahead of **PR-4** so the validators land first. Depends on: PR-7 is the shape we rejected.""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t1\t\t"

    def test_should_keep_reading_pr_headings_through_the_plan_reader_when_prose_bolds_another_pr(self, tmp_path):
        plan = write_plan(tmp_path, "heading-with-bold-reference", """\
### PR-1. Naming and validators

**Tasks**: 1

**Depends on**: none

### PR-2. Core loop

Builds on **PR-1** once it merges.

**Tasks**: 2

**Depends on**: PR-1""")

        result = run_reader(tmp_path, plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t1\t\t\nPR-2\t2\tPR-1\t"


class TestFences:
    def test_should_keep_reading_prs_after_a_fenced_line_that_starts_with_a_section_heading_marker(self, tmp_path):
        plan = write_plan(tmp_path, "fenced-section-heading", """\
1. **PR-1** - Naming and validators. Tasks: 1, 2, 3. Depends on: none.

```
## Not a real heading, just sample doc text quoted in the fence
```

2. **PR-2** - Worktree hygiene. Tasks: 4. Depends on: none.""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t1, 2, 3\t\t\nPR-2\t4\t\t"

    def test_should_ignore_a_fenced_pr_heading_shown_as_sample_markup(self, tmp_path):
        plan = write_plan(tmp_path, "fenced-entry-heading", """\
### PR-1. Naming and validators

**Tasks**: 1

**Depends on**: none

Written like:
```
### PR-9. Example heading shown as sample markup

**Tasks**: 9
```
""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t1\t\t"

    def test_should_keep_reading_prs_after_a_longer_fence_that_wraps_a_shorter_fenced_sample(self, tmp_path):
        plan = write_plan(tmp_path, "nested-longer-fence-heading", """\
### PR-1. Naming and validators

**Tasks**: 1

**Depends on**: none

`````markdown
````mermaid
## Heading quoted as sample markup inside the nested block
````
`````

### PR-2. Core loop

**Tasks**: 2

**Depends on**: PR-1""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t1\t\t\nPR-2\t2\tPR-1\t"

    def test_should_ignore_a_pr_heading_quoted_inside_a_longer_fence_wrapping_a_shorter_sample(self, tmp_path):
        plan = write_plan(tmp_path, "nested-longer-fence-entry", """\
### PR-1. Naming and validators

**Tasks**: 1

**Depends on**: none

`````markdown
````mermaid
### PR-9. Phantom entry quoted as sample markup

**Tasks**: 9
````
`````
""")

        result = run_script(tmp_path, plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t1\t\t"

    def test_should_not_close_a_fence_on_an_inner_line_that_carries_an_info_string(self, tmp_path):
        plan = write_plan(tmp_path, "info-string-closer", """\
### PR-1. Naming and validators

**Tasks**: 1

**Depends on**: none

```
```mermaid
### PR-9. Phantom entry quoted as sample markup

**Tasks**: 9
```

### PR-2. Core loop

**Tasks**: 2

**Depends on**: PR-1""")

        result = run_script(tmp_path, plan)

        assert rows(result) == "PR-1\t1\t\t\nPR-2\t2\tPR-1\t"

    def test_should_keep_reading_a_numbered_pr_list_when_a_fenced_example_shows_a_pr_heading(
        self, tmp_path, parse_pr_breakdown, capsysbinary
    ):
        plan = write_plan(tmp_path, "legacy-fenced-heading", LEGACY_LIST_WITH_FENCED_HEADING)

        assert parse_pr_breakdown([str(plan)]) == 0
        assert capsysbinary.readouterr().out.rstrip(b"\n") == b"PR-1\t1, 2\t\t\nPR-2\t3\tPR-1\tfeat-core/pr2"

    def test_should_give_the_same_numbered_pr_rows_through_the_plan_reader_when_a_fenced_example_shows_a_pr_heading(self, tmp_path):
        plan = write_plan(tmp_path, "legacy-fenced-heading-reader", LEGACY_LIST_WITH_FENCED_HEADING)

        result = run_reader(tmp_path, plan)

        assert result.returncode == 0
        assert rows(result) == "PR-1\t1, 2\t\t\nPR-2\t3\tPR-1\tfeat-core/pr2"

    def test_should_fail_closed_when_a_backtick_fence_is_left_open_at_eof(self, tmp_path):
        plan = write_raw(
            tmp_path,
            "unclosed-backtick",
            "## PR Breakdown\n\n1. **PR-1** - Naming and validators. Tasks: 1.\n\n```\nunclosed fence\n",
        )

        assert run_script(tmp_path, plan).returncode == 2

    def test_should_fail_closed_when_a_tilde_fence_is_left_open_at_eof(self, tmp_path):
        plan = write_raw(
            tmp_path,
            "unclosed-tilde",
            "## PR Breakdown\n\n1. **PR-1** - Naming and validators. Tasks: 1.\n\n~~~\nunclosed fence\n",
        )

        assert run_script(tmp_path, plan).returncode == 2

    def test_should_fail_closed_naming_the_opener_when_a_fence_after_the_pr_breakdown_never_closes(self, tmp_path):
        plan = write_raw(
            tmp_path,
            "unclosed-after-section",
            "## PR Breakdown\n\n1. **PR-1** - Naming and validators. Tasks: 1. Depends on: none.\n\n"
            "## Risks\n\nSample:\n~~~\nnever closed\n",
        )

        result = run_script(tmp_path, plan)

        assert result.returncode == 2
        assert result.stdout == ""
        assert result.stderr.rstrip("\n") == f"error: unclosed code fence opened at line 8 in {plan}"


class TestNothingToParse:
    def test_should_report_nothing_to_parse_for_a_single_pr_plan(self, tmp_path):
        plan = write_raw(tmp_path, "single-pr", "## PR Breakdown\n\nSingle PR.\n")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert result.stdout == ""

    def test_should_exit_1_when_no_pr_breakdown_section_exists(self, tmp_path):
        plan = write_raw(tmp_path, "no-section", "## Other Section\n\nsome content\n")

        result = run_script(tmp_path, plan)

        assert result.returncode == 1
        assert result.stdout == ""

    def test_should_exit_2_when_the_pr_breakdown_has_prose_but_no_pr_entries(self, tmp_path):
        plan = write_raw(tmp_path, "no-pr-entries", "## PR Breakdown\n\nSome prose without PR entries.\n")

        assert run_script(tmp_path, plan).returncode == 2


class TestUsage:
    def test_should_exit_2_when_called_with_no_arguments(self, tmp_path):
        assert support.run_cli(tmp_path, "parse-pr-breakdown.py").returncode == 2

    def test_should_exit_2_when_called_with_two_plan_files(self, tmp_path):
        assert support.run_cli(tmp_path, "parse-pr-breakdown.py", tmp_path / "dummy1.md", tmp_path / "dummy2.md").returncode == 2

    def test_should_exit_2_when_the_plan_file_does_not_exist(self, tmp_path):
        assert support.run_cli(tmp_path, "parse-pr-breakdown.py", tmp_path / "does-not-exist.md").returncode == 2
