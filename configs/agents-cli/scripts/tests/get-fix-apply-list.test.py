import importlib.util
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
SCRIPT = SCRIPTS / "get-fix-apply-list.py"
sys.path.insert(0, str(CHECKOUT_SCRIPTS / "tests"))
run_python_cli = importlib.import_module("python_cli").run_python_cli

FIX_RULING = "**Standards check**: Fix\n"
SKIP_RULING = (
    '**Standards check**: Skip - "Split a function past the limit"; '
    "considered fix: extract the date parsing\n"
    "SKIPPED (judge ruled Skip)\n"
)

MERGED_VERDICT_BODY = f"""# quality-gate verdict

## Deferred metrics (1)

### 1. [metrics] Mutation score deferred for billing/parse.py

## Open violations (2)

- `parse_invoice` in billing/parse.py:12 - cyclomatic complexity 14 (limit 10)
  **Record**: `cyclomatic billing/parse.py:12 parse_invoice`
- `load_rows` in billing/load.py:40 - cyclomatic complexity 12 (limit 10)
  **Record**: `cyclomatic billing/load.py:40 load_rows`

## Duplication candidates (1)

- billing/parse.py:10 - test duplication 1.00 (limit 0.82)
  **Record**: `test_duplication billing/parse.py:10 ~ billing/load.py:5`

## Findings

### 2. 🔴 [Important][metrics] Split `parse_invoice` by input format

**Record**: `cyclomatic billing/parse.py:12 parse_invoice`

### 3. 🟡 [Recommended][metrics] Extract the shared row fixture

**Record**: `test_duplication billing/parse.py:10 ~ billing/load.py:5`

{SKIP_RULING}
### 4. 🟡 [Recommended][refactor] Split the long function in billing/load.py

### 5. 🟢 [Nit][auto-review] Null dereference in the invoice parser

### 6. 🟢 [Nit][test-sdd] Missing planned test - task 2: "sums a column"

### 7. 🟢 [Nit] Untagged finding about a missing planned test

### 8. [Done]🔴 [Important][refactor] Already applied extraction

### 10. 🔴 [Important][auto-review] Wrong tax base in the invoice total

{SKIP_RULING}
## Dismissed records

- `cyclomatic billing/load.py:40 load_rows`: "Split a function past the limit" fits a table-driven loader badly; considered fix: one branch per column

## Fix review (1)

### 11. 🔴 [Important][refactor] Extraction still pending review
"""


def _run(verdict, *flags):
    return run_python_cli(CHECKOUT_SCRIPTS / SCRIPT.name, *flags, verdict)


@pytest.fixture
def run_apply_list(monkeypatch, capsys):
    module = _load_apply_list()

    def run(verdict, *flags):
        command = [str(SCRIPT), *flags, str(verdict)]
        monkeypatch.setattr(sys, "argv", command)
        with pytest.raises(SystemExit) as exit_info:
            module.main()
        returncode = exit_info.value.code
        assert isinstance(returncode, int)
        captured = capsys.readouterr()
        return subprocess.CompletedProcess(
            command, returncode, captured.out, captured.err
        )

    return run


def _write(tmp_path, body):
    verdict = tmp_path / "verdict_quality-gate_master_2026-11-17_10:00.md"
    verdict.write_text(body, encoding="utf-8")
    return verdict


LEGACY_QUESTION_VERDICT = """## Findings

### 9. [QUESTION][Recommended][auto-review] src/billing/tax.py
"""


def _load_apply_list():
    spec = importlib.util.spec_from_file_location("get-fix-apply-list", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _entry_numbers(verdict_text, today):
    module = _load_apply_list()
    entries = module.list_in_scope_entries(verdict_text, today=today)
    return [entry["number"] for entry in entries]


class TestLegacyQuestionHeading:
    def test_should_exclude_a_legacy_question_heading_through_the_removal_date(self):
        numbers = _entry_numbers(LEGACY_QUESTION_VERDICT, date(2026, 12, 25))

        assert numbers == []

    def test_should_stop_silently_excluding_a_legacy_question_heading_the_day_after_the_removal_date(
        self,
    ):
        numbers = _entry_numbers(LEGACY_QUESTION_VERDICT, date(2026, 12, 26))

        assert numbers == ["9"]


class TestLegacyHeadingWithoutFarol:
    def test_should_still_list_an_entry_whose_heading_has_no_farol(
        self, tmp_path
    ):
        verdict = _write(
            tmp_path,
            "## Findings\n\n### 1. [Important][refactor] Split the parser\n",
        )

        completed = subprocess.run(
            [sys.executable, str(CHECKOUT_SCRIPTS / SCRIPT.name), str(verdict)],
            capture_output=True,
            text=True,
        )

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["1"]


class TestEntriesTheFixStepApplies:
    def test_should_list_only_the_in_scope_entries_the_judge_did_not_skip_in_file_order(
        self, tmp_path, run_apply_list
    ):
        verdict = _write(tmp_path, MERGED_VERDICT_BODY)

        completed = run_apply_list(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["2", "4", "5"]

    def test_should_never_list_a_numbered_entry_under_a_raw_metrics_record_section_since_only_judge_findings_enter(
        self, tmp_path
    ):
        verdict = _write(
            tmp_path,
            "## Open violations (1)\n\n"
            "### 1. Cyclomatic complexity of `parse_invoice` in billing/parse.py - 14, limit 10\n\n"
            "## Gate input violations (1)\n\n"
            "### 2. Missing coverage input in billing/parse.py - 0 lines measured\n\n"
            "## Findings\n\n"
            "### 3. 🔴 [Important][metrics] Split `parse_invoice` by input format\n",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["3"]

    def test_should_print_nothing_when_no_entry_is_in_scope(self, tmp_path):
        verdict = _write(
            tmp_path,
            "## Findings\n\n### 1. 🟢 [Nit][test-sdd] Missing planned test\n",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == ""

    def test_should_list_a_scout_finding_ruled_fix_while_leaving_off_a_scout_finding_the_judge_skipped_or_the_human_marked_done(
        self, tmp_path
    ):
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            "### 1. 🟡 [Recommended][scout] Stale retry comment in the invoice parser\n\n"
            f"**Scout task**: #43\n\n{FIX_RULING}\n"
            "### 2. 🟢 [Nit][scout] Dead config key in billing/settings.py\n\n"
            f"**Scout task**: #44\n\n{SKIP_RULING}\n"
            "### 3. [Done]🟢 [Nit][scout] Unused mock in the parser spec\n\n"
            f"**Scout task**: #45\n\n{FIX_RULING}",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["1"]

    def test_should_leave_off_an_entry_the_judge_ruled_invalid_and_still_pass_its_ruling_check(
        self, tmp_path
    ):
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            "### 1. 🟡 [Recommended][auto-review] Null dereference in the parser\n\n"
            "INVALID (the parser guards the null at billing/parse.py:20)\n\n"
            "### 2. 🔴 [Important][refactor] Split the parser\n\n"
            f"{FIX_RULING}",
        )

        listed = _run(verdict)
        checked = _run(verdict, "--check")

        assert listed.returncode == 0, listed.stderr
        assert listed.stdout.splitlines() == ["2"]
        assert checked.returncode == 0, checked.stdout

    def test_should_exit_1_naming_the_file_when_the_verdict_is_unreadable(
        self, tmp_path
    ):
        completed = _run(tmp_path / "missing.md")

        assert completed.returncode == 1
        assert "missing.md" in completed.stderr


class TestJudgeCandidates:
    @pytest.mark.parametrize("body", ["# Unassembled verdict\n", "```md\n## Findings\n```\n"])
    def test_should_reject_a_verdict_without_a_real_findings_section(self, tmp_path, body):
        completed = _run(_write(tmp_path, body), "--candidates")

        assert completed.returncode == 1
        assert "missing ## Findings" in completed.stderr
        assert completed.stdout == ""

    def test_should_succeed_with_no_judge_candidates_when_only_a_planned_test_is_missing(self, tmp_path):
        verdict = _write(
            tmp_path,
            "## Findings\n\n### 1. 🟢 [Nit][test-sdd] Missing planned test\n",
        )

        completed = _run(verdict, "--candidates")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == ""

    def test_should_list_work_for_the_judge_using_the_existing_apply_filter(
        self, tmp_path, run_apply_list
    ):
        completed = run_apply_list(_write(tmp_path, MERGED_VERDICT_BODY), "--candidates")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["2", "4", "5"]

    def test_should_fail_candidate_selection_when_a_required_sites_file_is_missing(self, tmp_path):
        missing_sites = tmp_path / "missing-sites.txt"
        verdict = _write(
            tmp_path,
            "## Findings\n\n### 1. 🔴 [Important][auto-review] Wrong tax base\n\n"
            f"**Sites file**: {missing_sites}\n\n"
            "### 2. 🔴 [Important][auto-review] Wrong discount total\n",
        )

        completed = _run(verdict, "--candidates")

        assert completed.returncode == 1
        assert f"sites file missing: {missing_sites}" in completed.stderr
        assert completed.stdout == ""


PRE_EXISTING_HEADINGS = [
    "🟢 [Nit][refactor][Pre-Existing] Rename the parser helper",
    "🟢 [Nit][refactor][LINTER GAP][Pre-Existing] Unused import in billing/load.py",
    "🔴 [Important][metrics][Pre-Existing] Split `load_rows` by column type",
    "🟡 [Recommended][auto-review][Pre-Existing] Null dereference in the loader",
    "🟡 [Recommended][scout][Pre-Existing] Stale retry comment in the parser",
]

SKIP_WITHOUT_SKIPPED_LINE = (
    '**Standards check**: Skip - "Split a function past the limit"; '
    "considered fix: extract the date parsing\n"
)


def _pre_existing_verdict(heading, ruling):
    return (
        "## Findings\n\n"
        f"### 1. {heading}\n\n{ruling}\n"
        f"### 2. 🔴 [Important][refactor] Split the parser\n\n{FIX_RULING}"
    )


class TestPreExistingFinding:
    @pytest.mark.parametrize("heading", PRE_EXISTING_HEADINGS)
    def test_should_leave_a_pre_existing_finding_off_the_list_even_when_the_judge_ruled_fix(
        self, tmp_path, heading
    ):
        verdict = _write(tmp_path, _pre_existing_verdict(heading, FIX_RULING))

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["2"]

    @pytest.mark.parametrize("heading", PRE_EXISTING_HEADINGS)
    def test_should_not_check_the_ruling_of_a_pre_existing_finding_since_it_is_never_applied(
        self, tmp_path, heading
    ):
        verdict = _write(
            tmp_path, _pre_existing_verdict(heading, SKIP_WITHOUT_SKIPPED_LINE)
        )

        completed = _run(verdict, "--check")

        assert completed.returncode == 0, completed.stdout
        assert completed.stdout == ""


DROPPED_AND_PRE_EXISTING_VERDICT = """## Findings

### 1. 🔴 [Important][Pre-Existing][auto-review] Unescaped shell argument

### 2. 🟢 [Nit][auto-review] Wrong tax base in the invoice total

## Dropped (1)

### 3. 🟢 [Nit][auto-review] Rename the parser helper
"""


NIT_CAP_DROP_VERDICT = """## Findings

### 1. 🟡 [Recommended][auto-review] Wrong tax base in the invoice total

### 2. 🟢 [Nit][auto-review] Rename the parser helper

## Dropped

- Rename the parser helper - src/parse.py:7 - dropped by the nit cap - line 0123456789ab
"""


class TestFindingsKeptOutOfTheFixStep:
    def test_excludes_dropped_findings_even_when_marked_with_details(self, tmp_path):
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            "### 1. 🟡 [Recommended][auto-review] Correct the invoice tax base\n\n"
            "### 2. [AI?: which parser?]🟢 [Nit][auto-review] Rename the parser helper\n\n"
            "### 3. [AI: consider the fixture]🟢 [Nit][refactor] Move the row fixture\n\n"
            "### 4. [AI!: fix all branches]🟢 [Nit][refactor] Inline the tax helper\n\n"
            "## Dropped\n\n"
            "- Rename the parser helper - src/parse.py:7 - dropped by the nit cap\n"
            "- Move the row fixture - tests/parse.py:8 - dropped by the nit cap\n"
            "- Inline the tax helper - src/billing.py:9 - dropped by the nit cap\n",
        )

        completed = _run(verdict, "--candidates")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["1"]

    def test_should_leave_out_a_finding_the_dropped_section_lists_by_bullet(
        self, tmp_path
    ):
        verdict = _write(tmp_path, NIT_CAP_DROP_VERDICT)

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["1"]

    def test_should_keep_a_dropped_finding_and_a_pre_existing_finding_out_of_the_list_automatic_fixes_consume(
        self, tmp_path
    ):
        verdict = _write(tmp_path, DROPPED_AND_PRE_EXISTING_VERDICT)

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["2"]

    def test_should_leave_a_pre_existing_finding_out_of_the_sites_list_too(
        self, tmp_path
    ):
        sites_path = tmp_path / "sites-1.txt"
        sites_path.write_text("src/a.py:1\n", encoding="utf-8")
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            "### 1. 🔴 [Important][Pre-Existing][auto-review] Unescaped shell argument\n\n"
            f"**Sites file**: {sites_path}\n",
        )

        completed = _run(verdict, "--sites")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == ""

    def test_should_select_a_scout_finding_next_to_a_pre_existing_scout_finding(
        self, tmp_path
    ):
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            "### 1. 🔴 [Important][scout][Pre-Existing] Unescaped shell argument\n\n"
            "### 2. 🔴 [Important][scout] Unescaped shell argument\n",
        )

        completed = _run(verdict)

        assert completed.stdout.splitlines() == ["2"]

    def test_should_leave_an_intent_finding_for_the_author_to_answer(self, tmp_path):
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            "### 1. 🔴 [Important][auto-review] Wrong tax base in the invoice total\n\n"
            "### 2. 🟡 [Recommended][Intent][auto-review] Change states no intent\n\n"
            "### 3. 🟡 [Recommended][Intent][scout] Change states no intent\n",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["1"]

    def test_should_leave_a_harness_finding_for_its_own_harness_task(self, tmp_path):
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            "### 1. 🔴 [Important][auto-review] Wrong tax base in the invoice total\n\n"
            "### 2. 🔴 [Important][Harness][scout] Retry ignores the headroom gate\n\n"
            "### 3. 🔴 [Important][Harness][auto-review] Retry ignores the headroom gate\n",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["1"]

    def test_should_apply_behavior_findings_and_leave_proof_findings_for_review(self, tmp_path):
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            "### 1. 🔴 [Important][auto-review][correctness] Wrong invoice total\n\n"
            "### 2. 🔴 [Important][auto-review][proof-review] Check receipt is missing\n\n"
            "### 3. 🔴 [Important][auto-review][verification-evidence] Test log is missing\n",
        )

        completed = _run(verdict, "--candidates")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["1"]

    def test_should_leave_a_harness_finding_out_of_the_sites_list_too(self, tmp_path):
        sites_path = tmp_path / "sites-1.txt"
        sites_path.write_text("src/a.py:1\n", encoding="utf-8")
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            "### 1. 🔴 [Important][Harness][auto-review] Retry ignores the headroom gate\n\n"
            f"**Sites file**: {sites_path}\n",
        )

        completed = _run(verdict, "--sites")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == ""

    def test_should_leave_an_intent_finding_out_of_the_sites_list_too(self, tmp_path):
        sites_path = tmp_path / "sites-1.txt"
        sites_path.write_text("src/a.py:1\n", encoding="utf-8")
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            "### 1. 🟡 [Recommended][Intent][auto-review] Change states no intent\n\n"
            f"**Sites file**: {sites_path}\n",
        )

        completed = _run(verdict, "--sites")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout == ""


class TestFencedTextInsideAnEntryBody:
    def test_should_not_start_a_finding_at_a_heading_line_inside_a_code_fence(
        self, tmp_path
    ):
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            "### 1. 🔴 [Important][refactor] Split the parser\n\n"
            "```md\n### 99. 🔴 [Important][refactor] x\n```\n",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["1"]

    def test_should_keep_an_entry_on_the_list_when_its_skipped_line_sits_inside_a_code_fence(
        self, tmp_path
    ):
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            "### 1. 🔴 [Important][refactor] Split the parser\n\n"
            "```\nSKIPPED (judge ruled Skip)\n```\n",
        )

        completed = _run(verdict)

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == ["1"]


def _finding(ruling, section="## Findings", heading="### 4. 🔴 [Important][refactor] Split"):
    return f"{section}\n\n{heading}\n\n{ruling}"


class TestJudgeRulingCheck:
    def test_should_validate_and_list_every_fix_ruled_with_a_reason_to_exceed_the_guide(
        self, tmp_path
    ):
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            "### 1. 🟡 [Recommended][refactor] Extract the retry wrapper\n\n"
            f"{FIX_RULING}\n"
            "### 2. 🟡 [Recommended][auto-review] Retry the first invoice request\n\n"
            "**Standards check**: Fix - Otherwise a transient error drops an invoice.\n\n"
            "### 3. 🟢 [Nit][refactor] Fix the on-call command in the log\n\n"
            "**Standards check**: Fix - The command currently targets the production queue.\n",
        )

        checked = _run(verdict, "--check")
        listed = _run(verdict)

        assert checked.returncode == 0, checked.stdout
        assert listed.returncode == 0, listed.stderr
        assert listed.stdout.splitlines() == ["1", "2", "3"]

    def test_should_reject_a_fix_ruling_with_an_empty_exception_reason(self, tmp_path):
        verdict = _write(tmp_path, _finding("**Standards check**: Fix - \n"))

        completed = _run(verdict, "--check")

        assert completed.returncode == 1
        assert completed.stdout.startswith("4: ")

    def test_should_flag_an_entry_holding_two_standards_check_lines(self, tmp_path):
        verdict = _write(tmp_path, _finding(FIX_RULING + FIX_RULING))

        completed = _run(verdict, "--check")

        assert completed.returncode == 1
        assert completed.stdout.startswith("4: ")
        assert "more than one" in completed.stdout

    def test_should_flag_a_ruling_that_is_neither_fix_nor_a_skip_with_a_rule_and_a_considered_fix(
        self, tmp_path
    ):
        verdict = _write(
            tmp_path,
            _finding('**Standards check**: Skip - "a rule"\nSKIPPED (judge ruled Skip)\n'),
        )

        completed = _run(verdict, "--check")

        assert completed.returncode == 1
        assert completed.stdout.startswith("4: ")
        assert "considered fix" in completed.stdout

    def test_should_flag_a_skip_whose_considered_fix_is_empty(self, tmp_path):
        verdict = _write(
            tmp_path,
            _finding(
                '**Standards check**: Skip - "a rule"; considered fix: \n'
                "SKIPPED (judge ruled Skip)\n"
            ),
        )

        completed = _run(verdict, "--check")

        assert completed.returncode == 1
        assert completed.stdout.startswith("4: ")

    def test_should_flag_a_skip_with_no_skipped_line_after_it(self, tmp_path):
        verdict = _write(
            tmp_path,
            _finding(
                '**Standards check**: Skip - "Split a function past the limit"; '
                "considered fix: extract the date parsing\n"
            ),
        )

        completed = _run(verdict, "--check")

        assert completed.returncode == 1
        assert completed.stdout.startswith("4: ")
        assert "SKIPPED" in completed.stdout

    def test_should_flag_a_skip_that_cites_a_standards_file_by_name_instead_of_quoting_the_rule(
        self, tmp_path
    ):
        verdict = _write(
            tmp_path,
            _finding(
                '**Standards check**: Skip - "code-standards says keep it"; '
                "considered fix: extract the date parsing\n"
                "SKIPPED (judge ruled Skip)\n"
            ),
        )

        completed = _run(verdict, "--check")

        assert completed.returncode == 1
        assert completed.stdout.startswith("4: ")
        assert "quote" in completed.stdout

    def test_should_accept_a_fix_a_no_ruling_entry_and_a_well_formed_skip(
        self, tmp_path
    ):
        verdict = _write(
            tmp_path,
            "## Findings\n\n"
            f"### 1. 🔴 [Important][refactor] Split the parser\n\n{FIX_RULING}\n"
            "### 2. 🔴 [Important][metrics] No ruling yet\n\n"
            f"### 3. 🔴 [Important][auto-review] Wrong tax base\n\n{SKIP_RULING}",
        )

        completed = _run(verdict, "--check")

        assert completed.returncode == 0, completed.stdout
        assert completed.stdout == ""


def _check_candidates(run_apply_list, tmp_path, verdict, candidates="4\n"):
    candidate_file = tmp_path / "judge-candidates.txt"
    candidate_file.write_text(candidates, encoding="utf-8")
    return run_apply_list(verdict, "--check", "--candidates-file", str(candidate_file))


class TestRequiredJudgeRulings:
    @pytest.mark.parametrize(
        "ruling",
        [
            FIX_RULING,
            "**Standards check**: Fix - Drops an invoice without a retry.\n",
            SKIP_RULING,
            "INVALID (the retry already exists at billing/retry.py:22)\n",
        ],
    )
    def test_should_accept_each_explicit_ruling_for_a_saved_candidate(
        self, tmp_path, ruling, run_apply_list
    ):
        completed = _check_candidates(run_apply_list, tmp_path, _write(tmp_path, _finding(ruling)))

        assert completed.returncode == 0, completed.stderr or completed.stdout

    @pytest.mark.parametrize(
        ("ruling", "reason"),
        [
            ("", "exactly one"),
            ("INVALID ()\n", "INVALID"),
            ("INVALID (reason\n", "INVALID"),
            (FIX_RULING + "INVALID (reason)\n", "exactly one"),
            (FIX_RULING + "SKIPPED (judge ruled Skip)\n", "SKIPPED"),
        ],
    )
    def test_should_reject_missing_or_conflicting_rulings(
        self, tmp_path, ruling, reason, run_apply_list
    ):
        completed = _check_candidates(run_apply_list, tmp_path, _write(tmp_path, _finding(ruling)))

        assert completed.returncode == 1
        assert completed.stdout.startswith("4: ")
        assert reason in completed.stdout

    @pytest.mark.parametrize("ids", ["", "4\n4\n", "4\nunknown\n"])
    def test_should_reject_a_malformed_candidate_file(self, tmp_path, ids, run_apply_list):
        verdict = _write(tmp_path, _finding(FIX_RULING))

        completed = _check_candidates(run_apply_list, tmp_path, verdict, ids)

        assert completed.returncode == 1
        assert "judge-candidates.txt" in completed.stderr

    @pytest.mark.parametrize(
        "entry", ["", f"### 4. 🔴 [Important][refactor] Split\n\n{FIX_RULING}\n"]
    )
    def test_should_require_the_candidate_to_appear_once_in_the_final_verdict(
        self, tmp_path, entry, run_apply_list
    ):
        verdict = _write(tmp_path, f"## Findings\n\n{entry}{entry}")

        completed = _check_candidates(run_apply_list, tmp_path, verdict)

        assert completed.returncode == 1
        assert completed.stdout.startswith("4: ")
        assert "exactly once" in completed.stdout


def _bug_class_verdict(sites_path):
    return (
        "## Findings\n\n"
        "### 1. 🔴 [Important][auto-review] Unescaped shell argument\n\n"
        "**🔴 [Important]**\n\n"
        "The argument reaches the shell at 12 sites; the first 5 follow.\n\n"
        "- src/a.py:1\n- src/a.py:2\n- src/a.py:3\n- src/a.py:4\n- src/a.py:5\n\n"
        f"**Sites file**: {sites_path}\n\n"
        "### 2. 🟢 [Nit][auto-review] Plain finding with no site file\n"
    )


class TestSitesFile:
    def test_should_make_the_fix_cover_every_site_in_the_file_when_it_lists_more_sites_than_the_body(
        self, tmp_path, run_apply_list
    ):
        sites_path = tmp_path / "sites-1.txt"
        all_sites = [f"src/a.py:{line}" for line in range(1, 13)]
        sites_path.write_text("\n".join(all_sites) + "\n", encoding="utf-8")
        verdict = _write(tmp_path, _bug_class_verdict(sites_path))

        completed = run_apply_list(verdict, "--sites")

        assert completed.returncode == 0, completed.stderr
        assert completed.stdout.splitlines() == [f"1\t{site}" for site in all_sites]

    def test_should_fail_loudly_and_fix_nothing_for_the_finding_when_its_sites_file_is_missing(
        self, tmp_path
    ):
        sites_path = tmp_path / "sites-4.txt"
        verdict = _write(tmp_path, _bug_class_verdict(sites_path))

        sites = _run(verdict, "--sites")
        apply_list = _run(verdict)

        assert sites.returncode == 1
        assert f"sites file missing: {sites_path}" in sites.stderr
        assert sites.stdout == ""
        assert apply_list.returncode == 1
        assert f"sites file missing: {sites_path}" in apply_list.stderr
        assert apply_list.stdout.splitlines() == ["2"]


REVIEWED_SHA = "3f9c2a7e1b4d6058c9e2f7a1d3b5c8e0f2a4b6d8"
FIX_SHA = "8d1e4b7a0c3f6e9b2d5a8c1f4e7b0a3d6c9f2e5b"


def _anchored_verdict(sites_path):
    """Merged findings whose bodies open with an **Anchor**
    line: one with a sites file, one the judge skipped, and one
    applied with its **Fix anchor**."""
    return (
        "## Findings\n\n"
        "### 1. 🔴 [Important][auto-review] Wrong tax base in the invoice total\n\n"
        f"**Anchor**: {REVIEWED_SHA} billing/total.py:12-14 RIGHT\n\n"
        f"**Sites file**: {sites_path}\n\n"
        "### 2. 🟡 [Recommended][refactor] Split the long loader\n\n"
        f"**Anchor**: {REVIEWED_SHA} billing/load.py:40-88 RIGHT\n\n"
        f"{SKIP_RULING}\n"
        "### 3. [Done]🔴 [Important][auto-review] Fee rate read as a fraction\n\n"
        f"**Anchor**: {REVIEWED_SHA} billing/fees.py:42-42 RIGHT\n\n"
        f"APPLIED ({FIX_SHA[:8]})\n\n"
        f"**Fix anchor**: {FIX_SHA} billing/fees.py:42-43 RIGHT\n\n"
        "### 4. 🟢 [Nit][auto-review] Null dereference in the invoice parser\n\n"
        f"**Anchor**: {REVIEWED_SHA} billing/parse.py:7-7 LEFT\n"
    )


class TestFindingBodiesOpeningWithAnAnchorLine:
    def test_should_list_the_same_entries_and_sites_when_each_body_opens_with_an_anchor_line(
        self, tmp_path
    ):
        sites_path = tmp_path / "sites-1.txt"
        sites_path.write_text("billing/total.py:12\nbilling/credit.py:30\n", encoding="utf-8")
        verdict = _write(tmp_path, _anchored_verdict(sites_path))

        apply_list = _run(verdict)
        sites = _run(verdict, "--sites")

        assert apply_list.returncode == 0, apply_list.stderr
        assert apply_list.stdout.splitlines() == ["1", "4"]
        assert sites.returncode == 0, sites.stderr
        assert sites.stdout.splitlines() == ["1\tbilling/total.py:12", "1\tbilling/credit.py:30"]
