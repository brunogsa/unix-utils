import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_report_support import file_record, measured, report
from quality_metrics_support import (
    verdict_record_bullets as record_bullets,
    verdict_section as section,
)

debt = importlib.import_module("quality_metrics.debt")


def dead_code_record(file, line, name, kind="function", tool="vulture"):
    return {
        "file": file, "line": line, "function": None, "scope": "file",
        "metric": "dead_code", "value": 1, "limit": 0,
        "name": name, "kind": kind, "tool": tool,
    }


def mutant_record(file, line, mutator, replacement, status="survived"):
    return {
        "file": file, "line": line, "scope": "file", "metric": "mutation",
        "value": 1, "limit": 0, "mutator": mutator,
        "replacement": replacement, "status": status,
    }


def with_extras(**extras):
    run = measured(file_record("src/a.py", "size", 100, 512))
    run.update(extras)
    return run


class TestDeadCodeViolations:
    def test_should_list_each_unused_symbol_as_an_open_violation_with_file_line_name_kind_and_tool(self):
        run = measured(
            dead_code_record("src/a.py", 7, "unused_helper"),
            dead_code_record("web/b.ts", 3, "oldExport", "export", "knip"),
        )

        text = section(report.build_verdict(run), "Open violations")

        assert "(2)" in text.splitlines()[0]
        first, second = record_bullets(text)
        assert "src/a.py:7" in first and "unused_helper" in first
        assert "function" in first and "vulture" in first
        assert "web/b.ts:3" in second and "export" in second and "knip" in second

    def test_should_render_no_dead_code_candidates_section_now_that_dead_code_blocks(self):
        run = measured(dead_code_record("src/a.py", 7, "unused_helper"))

        assert "Dead code candidates" not in report.build_verdict(run)


class TestTypeCastCandidates:
    def test_should_list_each_type_cast_for_the_judge_under_its_own_section(self):
        record = file_record("src/a.ts", "type_casts", 1, 0)
        record["findings"] = [
            {"line": 4, "rule": "@typescript-eslint/consistent-type-assertions"},
        ]

        text = section(report.build_verdict(measured(record)), "Type cast candidates")

        assert "(1)" in text.splitlines()[0]
        assert "  - line 4: @typescript-eslint/consistent-type-assertions" in text.splitlines()


class TestDebt:
    def test_should_count_dead_code_type_casts_and_mutants_in_debt_like_duplication(self):
        dead = dead_code_record("src/a.py", 7, "unused_helper")
        cast_record = file_record("src/a.ts", "type_casts", 1, 0)
        mutant = mutant_record("src/a.py", 4, "ArithmeticOperator", "a - b")
        run = measured(file_record("src/a.py", "size", 100, 512), dead, cast_record)
        run["surviving_mutants"] = [mutant]
        minutes = sum(debt.minutes_for(item) for item in (dead, cast_record, mutant))

        text = section(report.build_verdict(run), "Debt")

        assert f"{minutes} min of remediation" in text


class TestMutantSections:
    def test_should_list_surviving_mutants_and_not_run_ranges(self):
        run = with_extras(
            surviving_mutants=[
                mutant_record("src/a.py", 4, "ArithmeticOperator", "a - b"),
                mutant_record("src/b.ts", 9, "EqualityOperator", "a !== b", "no coverage"),
            ],
            mutants_not_run=[
                {"file": "src/c.ts", "lines": "10-20", "label": "not run (budget)"}
            ],
        )

        verdict = report.build_verdict(run)

        survivors = section(verdict, "Surviving mutants")
        assert "(2)" in survivors.splitlines()[0]
        first, second = record_bullets(survivors)
        assert "src/a.py:4" in first and "ArithmeticOperator" in first
        assert "a - b" in first and "survived" in first
        assert "src/b.ts:9" in second and "no coverage" in second
        not_run = section(verdict, "Mutants not run")
        assert not_run.splitlines()[0] == "## Mutants not run (1)"
        [entry] = record_bullets(not_run)
        assert "src/c.ts" in entry and "10-20" in entry

    def test_should_render_neither_section_when_the_report_has_no_mutation_keys(self):
        verdict = report.build_verdict(with_extras())

        assert "Surviving mutants" not in verdict
        assert "Mutants not run" not in verdict


class TestFindingLines:
    def test_should_list_one_line_per_unused_code_finding(self):
        record = file_record("src/a.py", "unused_code", 2, 0)
        record["findings"] = [
            {"line": 3, "rule": "F401", "name": "os"},
            {"line": 9, "rule": "F841", "name": "tmp"},
        ]

        text = section(report.build_verdict(measured(record)), "Open violations")

        assert "line 3: F401 os" in text
        assert "line 9: F841 tmp" in text

    def test_should_list_one_line_per_type_error(self):
        record = file_record("src/a.py", "type_errors", 2, 0)
        record["errors"] = [
            {"line": 5, "rule": "reportArgumentType", "message": "str is not int"},
            {"line": 12, "rule": "reportCallIssue", "message": "too many args"},
        ]

        text = section(report.build_verdict(measured(record)), "Open violations")

        assert "line 5: reportArgumentType - str is not int" in text
        assert "line 12: reportCallIssue - too many args" in text


LEAKED_JEST_WORKER = {
    "pid": 48211,
    "command": "node /Users/dev/integrator/node_modules/jest-worker/build/workers/processChild.js",
    "rss_kb": 811008, "age_seconds": 5400,
    "repo": "/Users/dev/integrator", "is_repo_scout_candidate": True,
}


class TestLeakedProcesses:
    def test_should_list_each_killed_process_with_its_command_memory_age_and_repo(self):
        run = with_extras(leaked_processes={"killed": [LEAKED_JEST_WORKER]})

        text = section(report.build_verdict(run), "Leaked processes")

        [entry] = record_bullets(text)
        assert "pid 48211" in entry and LEAKED_JEST_WORKER["command"] in entry
        assert "RSS 792 MB" in entry and "age 90 min" in entry
        assert "repo /Users/dev/integrator" in entry

    def test_should_mark_a_killed_process_inside_the_measured_repo_as_a_repo_scout_candidate(self):
        run = with_extras(leaked_processes={"killed": [LEAKED_JEST_WORKER]})

        text = section(report.build_verdict(run), "Leaked processes")

        assert "candidate repo scout" in text

    BUSY_MACHINE = {
        "killed": [LEAKED_JEST_WORKER],
        "busiest_by_cpu": [{"pid": 501, "command": "Slack", "cpu_percent": 87.5, "rss_kb": 409600}],
        "busiest_by_rss": [{"pid": 502, "command": "Google Chrome", "cpu_percent": 3.0, "rss_kb": 2097152}],
    }

    def test_should_list_the_busiest_processes_in_their_own_counted_section_when_headroom_stayed_no_go(
        self,
    ):
        text = section(report.build_verdict(with_extras(leaked_processes=self.BUSY_MACHINE)), "Busiest processes")

        assert text.startswith("## Busiest processes (2)")
        assert record_bullets(text) == [
            "- busiest by CPU: pid 501 - Slack - CPU 87.5%, RSS 400 MB",
            "- busiest by RSS: pid 502 - Google Chrome - CPU 3.0%, RSS 2048 MB",
        ]

    def test_should_count_only_the_killed_processes_in_the_leaked_processes_heading_when_busiest_ones_are_listed(
        self,
    ):
        text = section(report.build_verdict(with_extras(leaked_processes=self.BUSY_MACHINE)), "Leaked processes")

        assert text.startswith("## Leaked processes (1)")
        assert len(record_bullets(text)) == 1

    def test_should_render_no_busiest_processes_section_when_none_was_sampled(self):
        verdict = report.build_verdict(with_extras(leaked_processes={"killed": [LEAKED_JEST_WORKER]}))

        assert "Busiest processes" not in verdict

    def test_should_render_no_leaked_process_section_when_no_reclaim_ran(self):
        verdict = report.build_verdict(with_extras(leaked_processes=None))

        assert "Leaked processes" not in verdict
