import importlib
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_functions_support import (
    PACKAGE_LINE, go_function_nested, measured_functions,
    violation_summary, write_declaration,
)
from quality_metrics_support import commit_all, git, head_of, make_repo, measure_report

functions = importlib.import_module("quality_metrics.functions")


def private_copy(tmp_path, directory, source, filename="report.ts"):
    path = tmp_path / directory / filename
    path.parent.mkdir()
    path.write_text(source)
    return functions.PinnedTarget(path, "ts", None, repo_path="src/report.ts")


class TestPinnedFunctionMeasurements:
    def test_should_reuse_immutable_measurements_across_private_copies_in_one_report(self, tmp_path):
        source = "function total() { return 1; }\n"
        first = private_copy(tmp_path, "head", source)
        second = private_copy(tmp_path, "resolved", source)
        expected = (functions.FunctionMeasure("total", 1, 1, 1, 1, 0, 0),)

        with patch.object(functions, "measure_functions", return_value=list(expected)) as measure:
            with functions.reuse_pinned_functions():
                assert first.functions == expected
                assert second.functions == expected

        assert measure.call_count == 1

    def test_should_measure_different_contents_at_the_same_repository_path(self, tmp_path):
        first = private_copy(tmp_path, "base", "function total() { return 1; }\n")
        second = private_copy(tmp_path, "head", "function total() { if (ready) return 1; }\n")
        before = functions.FunctionMeasure("total", 1, 1, 1, 1, 0, 0)
        after = functions.FunctionMeasure("total", 1, 1, 1, 2, 1, 0)

        with patch.object(functions, "measure_functions", side_effect=[[before], [after]]) as measure:
            with functions.reuse_pinned_functions():
                assert first.functions == (before,)
                assert second.functions == (after,)

        assert measure.call_count == 2

    def test_should_measure_typescript_declarations_separately_from_implementation_files(self, tmp_path):
        source = "declare function total(): number;\n"
        declaration = private_copy(tmp_path, "declarations", source, "report.d.ts")
        implementation = private_copy(tmp_path, "head", source)
        expected = functions.FunctionMeasure("total", 1, 1, 1, 1, 0, 0)

        with patch.object(functions, "measure_functions", side_effect=[[], [expected]]) as measure:
            with functions.reuse_pinned_functions():
                assert declaration.functions == ()
                assert implementation.functions == (expected,)

        assert measure.call_count == 2

    def test_should_retry_a_failed_measurement_for_another_copy_in_the_same_report(self, tmp_path):
        source = "function total() { return 1; }\n"
        first = private_copy(tmp_path, "head", source)
        second = private_copy(tmp_path, "resolved", source)
        expected = functions.FunctionMeasure("total", 1, 1, 1, 1, 0, 0)
        error = functions.FunctionToolError("lizard", "timed out")

        with patch.object(functions, "measure_functions", side_effect=[error, [expected]]) as measure:
            with functions.reuse_pinned_functions():
                with pytest.raises(functions.FunctionToolError, match="timed out"):
                    _ = first.functions
                assert second.functions == (expected,)

        assert measure.call_count == 2

    def test_should_remeasure_private_copies_after_the_report_ends(self, tmp_path):
        source = "function total() { return 1; }\n"
        first = private_copy(tmp_path, "head", source)
        second = private_copy(tmp_path, "next_report", source)
        expected = (functions.FunctionMeasure("total", 1, 1, 1, 1, 0, 0),)

        with patch.object(functions, "measure_functions", return_value=list(expected)) as measure:
            with functions.reuse_pinned_functions():
                assert first.functions == expected
            assert second.functions == expected

        assert measure.call_count == 2

    @staticmethod
    @pytest.mark.parametrize(
        "filename, language, repo_path, source",
        [
            pytest.param("report.ts", "ts", "src/report.ts", None, id="missing-file"),
            pytest.param("report.ts", "ts", None, "function total() {}", id="no-repo-path"),
            pytest.param("report.ts", "ts", "src/report.js", "function total() {}", id="suffix-mismatch"),
            pytest.param("report.sh", "bash", "src/report.sh", "total() { echo 1; }", id="bash"),
        ],
    )
    def test_should_measure_each_target_when_report_reuse_is_unavailable(
        tmp_path, filename, language, repo_path, source
    ):
        path = tmp_path / filename
        if source is not None:
            path.write_text(source)
        first = functions.PinnedTarget(path, language, None, repo_path=repo_path)
        second = functions.PinnedTarget(path, language, None, repo_path=repo_path)
        expected = (functions.FunctionMeasure("total", 1, 1, 1, 1, 0, 0),)

        with patch.object(functions, "measure_functions", return_value=list(expected)) as measure:
            with functions.reuse_pinned_functions():
                assert first.functions == expected
                assert second.functions == expected

        assert measure.call_count == 2


def nesting_review_report(tmp_path, repo, revision_range):
    declaration_path = write_declaration(tmp_path, ["nesting"])
    return measure_report(repo, declaration_path, "--diff", revision_range)


def repo_after_dropping(tmp_path, dropped_name, dropped_depth):
    keep = go_function_nested("keep_small", 1)
    repo = make_repo(
        tmp_path,
        {"report.go": PACKAGE_LINE + go_function_nested(dropped_name, dropped_depth) + keep},
    )
    base = head_of(repo)
    (repo / "report.go").write_text(PACKAGE_LINE + keep)
    commit_all(repo, f"drop {dropped_name}")
    return repo, base


class TestReviewMode:
    def test_should_measure_only_functions_the_diff_changes_adds_or_removes_in_review_mode(
        self, tmp_path
    ):
        repo = make_repo(
            tmp_path,
            {
                "report.go": PACKAGE_LINE
                + go_function_nested("untouched_deep", 5)
                + go_function_nested("edited_deep", 5)
                + go_function_nested("removed_deep", 5)
            },
        )
        base = head_of(repo)
        (repo / "report.go").write_text(
            PACKAGE_LINE
            + go_function_nested("untouched_deep", 5)
            + go_function_nested("edited_deep", 5).replace("return 0", "return 2")
            + go_function_nested("added_deep", 4)
        )
        commit_all(repo, "change the report")

        report = nesting_review_report(tmp_path, repo, f"{base}...HEAD")

        assert measured_functions(report, "nesting") == ["added_deep", "edited_deep"]
        assert violation_summary(report) == [
            ("added_deep", "nesting", 4, 3),
            ("edited_deep", "nesting", 5, 3),
        ]

    def test_should_list_a_removed_over_limit_function_as_resolved_with_its_last_score_and_no_violation(
        self, tmp_path
    ):
        repo, base = repo_after_dropping(tmp_path, "legacy_parse", 5)

        report = nesting_review_report(tmp_path, repo, f"{base}...HEAD")

        assert [
            (item["file"], item["function"], item["metric"], item["value"], item["limit"])
            for item in report["resolved"]
        ] == [("report.go", "legacy_parse", "nesting", 5, 3)]
        assert report["violations"] == []

    def test_should_leave_a_removed_function_under_every_limit_out_of_the_resolved_list(
        self, tmp_path
    ):
        repo, base = repo_after_dropping(tmp_path, "trim_cell", 1)

        report = nesting_review_report(tmp_path, repo, f"{base}...HEAD")

        assert report["resolved"] == []

    def test_should_not_list_as_resolved_an_over_limit_function_the_base_branch_added_after_the_fork(
        self, tmp_path
    ):
        repo = make_repo(
            tmp_path, {"report.go": PACKAGE_LINE + go_function_nested("shared_small", 1)}
        )
        git(repo, "checkout", "--quiet", "-b", "feature")
        git(repo, "checkout", "--quiet", "main")
        (repo / "report.go").write_text(
            PACKAGE_LINE + go_function_nested("shared_small", 1)
            + go_function_nested("main_only_deep", 5)
        )
        commit_all(repo, "main adds a deep function after the fork")
        git(repo, "checkout", "--quiet", "feature")
        (repo / "report.go").write_text(
            PACKAGE_LINE + go_function_nested("shared_small", 1).replace("return 0", "return 2")
        )
        commit_all(repo, "feature edits the report")

        report = nesting_review_report(tmp_path, repo, "main...HEAD")

        assert report["resolved"] == []

    def test_should_still_measure_a_file_the_base_branch_deleted_after_the_fork_and_the_branch_modified(
        self, tmp_path
    ):
        repo = make_repo(
            tmp_path, {"gone.go": PACKAGE_LINE + go_function_nested("edited_deep", 1)}
        )
        git(repo, "checkout", "--quiet", "-b", "feature")
        git(repo, "checkout", "--quiet", "main")
        git(repo, "rm", "--quiet", "gone.go")
        commit_all(repo, "main deletes the file after the fork")
        git(repo, "checkout", "--quiet", "feature")
        (repo / "gone.go").write_text(PACKAGE_LINE + go_function_nested("edited_deep", 5))
        commit_all(repo, "feature deepens the function")

        report = nesting_review_report(tmp_path, repo, "main...HEAD")

        assert violation_summary(report) == [("edited_deep", "nesting", 5, 3)]
        assert report["resolved"] == []

    def test_should_ignore_an_uncommitted_edit_when_measuring_the_committed_range(
        self, tmp_path
    ):
        repo = make_repo(
            tmp_path, {"report.go": PACKAGE_LINE + go_function_nested("edited_small", 1)}
        )
        base = head_of(repo)
        (repo / "report.go").write_text(
            PACKAGE_LINE + go_function_nested("edited_small", 1).replace("return 0", "return 2")
        )
        commit_all(repo, "change the committed function body")
        (repo / "report.go").write_text(PACKAGE_LINE + go_function_nested("edited_small", 6))

        report = nesting_review_report(tmp_path, repo, f"{base}...HEAD")

        assert violation_summary(report) == []
        assert [item["value"] for item in report["measurements"]
                if item["metric"] == "nesting"] == [1]


class TestResolvedReadsTheHeadRef:
    def test_should_list_a_removed_over_limit_function_as_resolved_when_only_the_working_tree_still_holds_it(
        self, tmp_path
    ):
        repo, base = repo_after_dropping(tmp_path, "legacy_parse", 5)
        brought_back = (
            PACKAGE_LINE + go_function_nested("legacy_parse", 5) + go_function_nested("keep_small", 1)
        )
        (repo / "report.go").write_text(brought_back)

        report = nesting_review_report(tmp_path, repo, f"{base}...HEAD")

        assert [item["function"] for item in report["resolved"]] == ["legacy_parse"]
