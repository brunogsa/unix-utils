"""Blackbox CLI tests for get-test-sdd-dispatch-list.py.

Fixtures: each test writes a throwaway verdict_test-sdd_*.md
under tmp_path and runs the script on it. Nothing reads the
live repo.

Headings use the farol form (a colored circle before the
severity tag). A fixture for the legacy read, which still
accepts the form with no farol, stays in that old form and
pins the script's "today", so it keeps its meaning once the
real date passes the removal day.

Usage:
  ./run-tests.py <this file>
"""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
SCRIPT = CHECKOUT_SCRIPTS / "get-test-sdd-dispatch-list.py"
sys.path.insert(0, str(CHECKOUT_SCRIPTS / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

# The last day the script still reads a heading with no farol.
LEGACY_LAST_DAY = "2026-12-25"
DAY_AFTER_LEGACY_LAST_DAY = "2026-12-26"
A_DAY_WITHIN_LEGACY_READ = "2026-11-25"

VERDICT_BODY = """# test-sdd verdict

## Findings

### 1. 🔴 [Important] Missing planned test - task 3: "parses a quoted field"

- **Task:** 3 - Parse quoted fields

### 2. 🟢 [Nit] Unplanned tests added by the branch

- tests/parse.test.ts:39 rejects an empty row

### 3. [Done]🔴 [Important] Missing planned test - task 4: "sums a column"

- **Task:** 4 - Sum a column

```md
### 4. 🔴 [Important] Missing planned test - task 9: "inside a fence"
```
"""


MERGED_VERDICT_BODY = """# quality-gate verdict

## Findings

### 1. 🔴 [Important][auto-review] Null dereference in parser

### 2. 🟡 [Recommended][refactor][LINTER GAP] Split the long function

### 3. 🟢 [Nit][metrics] CRAP score over the limit

### 4. 🟢 [Nit][test-sdd] Missing planned test - task 2: "x"
"""

FAROL_AND_NO_FAROL_VERDICT_BODY = """## Findings

### 1. 🔴 [Important] Missing planned test - task 3: "with a farol"

### 2. [Important] Missing planned test - task 4: "with no farol"
"""


def _run(verdict, today=None):
    arguments = [str(verdict)]
    if today is not None:
        arguments += ["--today", today]
    return run_python_cli(SCRIPT, *arguments)


@pytest.fixture
def dispatch_list(monkeypatch):
    monkeypatch.syspath_prepend(str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("get-test-sdd-dispatch-list", SCRIPTS / SCRIPT.name)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_main_prints_dispatchable_headings_and_reports_expired_headings(dispatch_list, monkeypatch, tmp_path, capsys):
    verdict = tmp_path / "verdict_quality-gate_example.md"
    eligible = "### 1. 🔴 [Important][test-sdd] Cover quoted fields"
    expired = "### 2. [Important] Cover invalid delimiters"
    verdict.write_text(
        "\n".join([
            "## Findings", eligible, expired,
            "### 3. 🔴 [Important][auto-review] Preserve quoted fields",
            "### 4. 🟢 [Nit][test-sdd] Unplanned tests added by the branch",
            "### 5. [Done]🔴 [Important][test-sdd] Cover duplicate fields",
            "APPLIED (0123456789ab)",
            "```md", "### 6. 🔴 [Important][test-sdd] Example only", "```",
        ]),
        encoding="utf-8",
    )
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), str(verdict), "--today", DAY_AFTER_LEGACY_LAST_DAY])

    dispatch_list.main()

    output = capsys.readouterr()
    assert output.out == eligible + "\n"
    assert output.err == (
        f"get-test-sdd-dispatch-list.py: unparsed heading, no farol (read ended {LEGACY_LAST_DAY}): {expired}\n"
    )


def test_main_reports_an_unreadable_verdict(dispatch_list, monkeypatch, tmp_path, capsys):
    missing = tmp_path / "missing.md"
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), str(missing)])

    with pytest.raises(SystemExit) as error:
        dispatch_list.main()

    output = capsys.readouterr()
    assert error.value.code == 1
    assert output.out == ""
    assert f"cannot read {missing}" in output.err


def test_main_help_explains_which_findings_go_to_the_tdd_chain(dispatch_list, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", [str(SCRIPT), "--help"])

    with pytest.raises(SystemExit) as error:
        dispatch_list.main()

    output = capsys.readouterr()
    assert error.value.code == 0
    paragraphs = [" ".join(paragraph.split()) for paragraph in output.out.split("\n\n")]
    assert (
        "Print the planned-test finding headings that go to the TDD chain, "
        "leaving out the unplanned-tests finding."
    ) in paragraphs
    assert output.err == ""


def _assert_nothing_dispatched(verdict, findings):
    verdict.write_text("## Findings\n\n" + findings, encoding="utf-8")

    completed = _run(verdict)

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout == ""


class TestTestSddFindingsSentToTddCoder:
    def test_keeps_required_tests_with_notes_and_questions(self, tmp_path):
        verdict = tmp_path / "verdict_quality-gate_master_2026-11-16_10:00.md"
        note = "### 1. [AI: use the csv fixture]🔴 [Important][test-sdd] Cover quoted fields"
        question = "### 2. [AI?: which delimiter is valid?]🟡 [Recommended][test-sdd] Cover invalid delimiters"
        unrelated = "### 3. [AI: keep this visible]🔴 [Important][auto-review] Preserve quoted fields"
        omitted = "### 4. [AI?: do we need these?]🟢 [Nit][test-sdd] Unplanned tests added by the branch"
        verdict.write_text(
            "\n\n".join(("## Findings", note, question, unrelated, omitted)),
            encoding="utf-8",
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), str(verdict), "--today", A_DAY_WITHIN_LEGACY_READ],
            capture_output=True,
            text=True,
        )

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [note, question]

    def test_excludes_a_planned_test_with_an_applied_outcome(self, tmp_path):
        _assert_nothing_dispatched(
            tmp_path / "verdict_quality-gate_master_2026-11-16_10:00.md",
            "### 1. [Done]🔴 [Important][test-sdd] Cover quoted fields\n\n"
            "APPLIED (0123456789ab)\n",
        )

    def test_should_keep_the_unplanned_tests_finding_off_the_tdd_green_coder_dispatch_list_while_a_missing_planned_test_stays_on_it(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_test-sdd_master_2026-11-15_10:00.md"
        verdict.write_text(VERDICT_BODY, encoding="utf-8")

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            '### 1. 🔴 [Important] Missing planned test - task 3: "parses a quoted field"',
            '### 3. [Done]🔴 [Important] Missing planned test - task 4: "sums a column"',
        ]

    def test_should_keep_a_finding_the_human_marked_for_address_verdicts_on_the_dispatch_list_whether_the_mark_carries_a_message_or_not(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_test-sdd_master_2026-11-15_10:00.md"
        verdict.write_text(
            "## Findings\n\n"
            "### 1. [AI!]🔴 [Important] Some planned test\n\n"
            "### 2. [AI!: use the csv fixture]🟡 [Recommended] Other test\n\n"
            "### 3. [AI! use the csv fixture]🟢 [Nit] Third test\n",
            encoding="utf-8",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            "### 1. [AI!]🔴 [Important] Some planned test",
            "### 2. [AI!: use the csv fixture]🟡 [Recommended] Other test",
            "### 3. [AI! use the csv fixture]🟢 [Nit] Third test",
        ]

    def test_should_keep_the_unplanned_tests_finding_off_the_dispatch_list_even_when_the_human_marked_it_for_address_verdicts(
        self, tmp_path
    ):
        _assert_nothing_dispatched(
            tmp_path / "verdict_test-sdd_master_2026-11-15_10:00.md",
            "### 3. [AI!]🟢 [Nit] Unplanned tests added by the branch\n",
        )

    def test_should_list_only_the_test_sdd_finding_from_a_merged_verdict_holding_one_finding_per_review_source(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_quality-gate_master_2026-11-16_10:00.md"
        verdict.write_text(MERGED_VERDICT_BODY, encoding="utf-8")

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            '### 4. 🟢 [Nit][test-sdd] Missing planned test - task 2: "x"',
        ]

    def test_should_keep_a_scout_finding_off_the_dispatch_list_since_it_is_a_lens_finding_not_a_missing_planned_test(
        self, tmp_path
    ):
        _assert_nothing_dispatched(
            tmp_path / "verdict_quality-gate_master_2026-11-17_10:00.md",
            "### 7. 🟡 [Recommended][scout] Stale retry comment in the invoice parser\n\n"
            "**Scout task**: #43\n",
        )

    def test_should_keep_the_unplanned_tests_finding_off_the_list_when_the_merged_verdict_tags_it_test_sdd(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_quality-gate_master_2026-11-16_10:00.md"

        _assert_nothing_dispatched(
            verdict,
            "### 2. 🟢 [Nit][test-sdd] Unplanned tests added by the branch\n",
        )

    def test_should_list_a_merged_test_sdd_finding_the_human_marked_done_or_marked_for_address_verdicts(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_quality-gate_master_2026-11-16_10:00.md"
        verdict.write_text(
            "## Findings\n\n"
            "### 4. [Done]🔴 [Important][test-sdd] Missing planned test - task 5\n\n"
            "### 5. [AI!: do it]🔴 [Important][test-sdd] Missing planned test - task 6\n",
            encoding="utf-8",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            "### 4. [Done]🔴 [Important][test-sdd] Missing planned test - task 5",
            "### 5. [AI!: do it]🔴 [Important][test-sdd] Missing planned test - task 6",
        ]

    # The rule this pins: a [Pre-Existing] finding from any
    # leg never enters the apply list - skills/quality-gate/
    # references/leg-dispatch-details.md.
    def test_should_keep_a_merged_test_sdd_finding_tagged_pre_existing_off_the_dispatch_list(
        self, tmp_path
    ):
        _assert_nothing_dispatched(
            tmp_path / "verdict_quality-gate_master_2026-11-16_10:00.md",
            '### 1. 🔴 [Important][test-sdd][Pre-Existing] Missing planned test - task 3: "old gap"\n',
        )

    def test_should_not_dispatch_it_if_a_verdict_file_finding_is_tagged_harness(
        self, tmp_path
    ):
        _assert_nothing_dispatched(
            tmp_path / "verdict_quality-gate_master_2026-11-16_10:00.md",
            '### 1. 🔴 [Important][test-sdd][Harness] Missing planned test - task 3: "gate gap"\n\n'
            '### 2. 🟡 [Recommended][Harness] Missing planned test - task 4: "lens-less gap"\n',
        )

    def test_should_not_dispatch_it_if_a_verdict_file_finding_is_tagged_intent(
        self, tmp_path
    ):
        _assert_nothing_dispatched(
            tmp_path / "verdict_quality-gate_master_2026-11-16_10:00.md",
            '### 1. 🔴 [Important][test-sdd][Intent] Missing planned test - task 3: "intended gap"\n\n'
            '### 2. 🟡 [Recommended][Intent] Missing planned test - task 4: "lens-less gap"\n',
        )

    def test_should_list_only_the_finding_the_branch_introduced_when_another_finding_is_tagged_pre_existing(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_test-sdd_master_2026-11-15_10:00.md"
        verdict.write_text(
            "## Findings\n\n"
            '### 1. 🔴 [Important][Pre-Existing] Missing planned test - task 3: "old gap"\n\n'
            '### 2. 🟡 [Recommended] Missing planned test - task 5: "rejects a blank CNPJ"\n',
            encoding="utf-8",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            '### 2. 🟡 [Recommended] Missing planned test - task 5: "rejects a blank CNPJ"',
        ]

    def test_should_keep_listing_findings_after_an_indented_fence_line_since_only_a_fence_at_column_zero_opens_a_code_block(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_test-sdd_master_2026-11-15_10:00.md"
        verdict.write_text(
            "## Findings\n\n"
            "- an indented fence inside a list item:\n"
            "  ```\n\n"
            '### 1. 🔴 [Important] Missing planned test - task 3: "after the indent"\n',
            encoding="utf-8",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            '### 1. 🔴 [Important] Missing planned test - task 3: "after the indent"',
        ]

    def test_should_leave_a_finding_off_the_dispatch_list_once_its_body_holds_a_skipped_annotation_line_while_an_unannotated_sibling_stays_listed(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_test-sdd_master_2026-11-15_10:00.md"
        verdict.write_text(
            "## Findings\n\n"
            '### 1. 🔴 [Important] Missing planned test - task 3: "already ruled"\n\n'
            "- **Task:** 3 - Parse quoted fields\n\n"
            "SKIPPED (needs an answer: which delimiter does the csv use?)\n\n"
            '### 2. 🔴 [Important] Missing planned test - task 4: "still open"\n\n'
            "- **Task:** 4 - Sum a column\n",
            encoding="utf-8",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            '### 2. 🔴 [Important] Missing planned test - task 4: "still open"',
        ]

    def test_should_leave_a_skipped_test_sdd_finding_off_the_list_when_the_merged_verdict_tags_it_test_sdd(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_quality-gate_master_2026-11-16_10:00.md"
        verdict.write_text(
            "## Findings\n\n"
            '### 1. 🟢 [Nit][test-sdd] Missing planned test - task 2: "ruled"\n\n'
            "SKIPPED (out of scope for this branch)\n\n"
            '### 2. 🟢 [Nit][test-sdd] Missing planned test - task 5: "open"\n\n'
            "## Other section\n",
            encoding="utf-8",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            '### 2. 🟢 [Nit][test-sdd] Missing planned test - task 5: "open"',
        ]

    def test_should_leave_a_test_sdd_finding_off_the_list_when_its_body_carries_an_invalid_line_at_column_zero_while_an_unannotated_sibling_stays_listed(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_test-sdd_master_2026-11-15_10:00.md"
        verdict.write_text(
            "## Findings\n\n"
            '### 1. 🔴 [Important] Missing planned test - task 3: "judged wrong"\n\n'
            "- **Task:** 3 - Parse quoted fields\n\n"
            "INVALID (the plan task never asked for this test)\n\n"
            '### 2. 🔴 [Important] Missing planned test - task 4: "still open"\n\n'
            "- **Task:** 4 - Sum a column\n",
            encoding="utf-8",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            '### 2. 🔴 [Important] Missing planned test - task 4: "still open"',
        ]

    def test_should_keep_listing_a_finding_whose_only_skipped_line_is_quoted_inside_a_fenced_code_block(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_test-sdd_master_2026-11-15_10:00.md"
        verdict.write_text(
            "## Findings\n\n"
            '### 1. 🔴 [Important] Missing planned test - task 3: "quotes a ruling"\n\n'
            "```\n"
            "SKIPPED (quoted from another verdict)\n"
            "```\n",
            encoding="utf-8",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            '### 1. 🔴 [Important] Missing planned test - task 3: "quotes a ruling"',
        ]

    def test_should_still_list_findings_of_a_verdict_written_before_the_scale_moved_off_high_medium_and_low(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_test-sdd_master_2026-11-10_10:00.md"
        verdict.write_text(
            "## Findings\n\n"
            '### 1. [HIGH] Missing planned test - task 3: "parses a quoted field"\n\n'
            '### 2. [MEDIUM][test-sdd] Missing planned test - task 4: "sums a column"\n\n'
            '### 3. [Done][LOW] Missing planned test - task 5: "trims a cell"\n',
            encoding="utf-8",
        )

        completed = _run(verdict, today=A_DAY_WITHIN_LEGACY_READ)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            '### 1. [HIGH] Missing planned test - task 3: "parses a quoted field"',
            '### 2. [MEDIUM][test-sdd] Missing planned test - task 4: "sums a column"',
            '### 3. [Done][LOW] Missing planned test - task 5: "trims a cell"',
        ]

    def test_fails_with_a_stderr_message_when_the_verdict_file_is_unreadable(
        self, tmp_path
    ):
        completed = _run(tmp_path / "verdict_test-sdd_missing.md")

        assert completed.returncode != 0
        assert completed.stderr.strip() != ""
        assert completed.stdout == ""


class TestHeadingWithNoFarolReadUntilItsRemovalDay:
    def test_should_list_both_a_farol_heading_and_a_heading_with_no_farol_while_today_is_before_the_removal_day(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_test-sdd_master_2026-11-15_10:00.md"
        verdict.write_text(FAROL_AND_NO_FAROL_VERDICT_BODY, encoding="utf-8")

        completed = _run(verdict, today=A_DAY_WITHIN_LEGACY_READ)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            '### 1. 🔴 [Important] Missing planned test - task 3: "with a farol"',
            '### 2. [Important] Missing planned test - task 4: "with no farol"',
        ]

    def test_should_still_list_both_headings_on_the_removal_day_itself(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_test-sdd_master_2026-11-15_10:00.md"
        verdict.write_text(FAROL_AND_NO_FAROL_VERDICT_BODY, encoding="utf-8")

        completed = _run(verdict, today=LEGACY_LAST_DAY)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            '### 1. 🔴 [Important] Missing planned test - task 3: "with a farol"',
            '### 2. [Important] Missing planned test - task 4: "with no farol"',
        ]

    def test_should_report_the_heading_with_no_farol_as_unparsed_on_stderr_from_the_day_after_the_removal_day_while_the_farol_heading_stays_listed(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_test-sdd_master_2026-11-15_10:00.md"
        verdict.write_text(FAROL_AND_NO_FAROL_VERDICT_BODY, encoding="utf-8")

        completed = _run(verdict, today=DAY_AFTER_LEGACY_LAST_DAY)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            '### 1. 🔴 [Important] Missing planned test - task 3: "with a farol"',
        ]
        assert (
            '### 2. [Important] Missing planned test - task 4: "with no farol"'
            in completed.stderr
        )
        assert LEGACY_LAST_DAY in completed.stderr


REVIEWED_SHA = "3f9c2a7e1b4d6058c9e2f7a1d3b5c8e0f2a4b6d8"
FIX_SHA = "8d1e4b7a0c3f6e9b2d5a8c1f4e7b0a3d6c9f2e5b"

ANCHORED_MERGED_VERDICT_BODY = f"""# quality-gate verdict

## Findings

### 1. [Done]🔴 [Important][auto-review] Null dereference in parser

**Anchor**: {REVIEWED_SHA} src/parse.ts:18-21 RIGHT

APPLIED ({FIX_SHA[:8]})

**Fix anchor**: {FIX_SHA} src/parse.ts:18-19 RIGHT

### 2. 🟢 [Nit][test-sdd] Missing planned test - task 2: "parses a quoted field"

- **Task:** 2 - Parse quoted fields

### 3. 🟡 [Recommended][refactor] Split the long function

**Anchor**: {REVIEWED_SHA} src/parse.ts:40-96 RIGHT
"""


class TestLensFindingsOpeningWithAnAnchorLine:
    def test_should_list_only_the_test_sdd_finding_when_the_lens_findings_around_it_open_with_anchor_lines(
        self, tmp_path
    ):
        verdict = tmp_path / "verdict_quality-gate_master_2026-12-03_10:00.md"
        verdict.write_text(ANCHORED_MERGED_VERDICT_BODY, encoding="utf-8")

        completed = _run(verdict, today=DAY_AFTER_LEGACY_LAST_DAY)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [
            '### 2. 🟢 [Nit][test-sdd] Missing planned test - task 2: "parses a quoted field"',
        ]
