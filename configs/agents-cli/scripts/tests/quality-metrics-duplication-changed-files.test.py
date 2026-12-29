import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    load_measure_script, make_changed_repo, make_repo, measure_report, run_measure,
)
from quality_metrics_duplication_support import (
    COSTING, DECLARATION, PRICING, measure_uncommitted_changes,
)
from worktree_test_support import CAPACITY, reserve


class TestDuplicationCorpusExcludedPaths:
    def test_should_ignore_a_tracked_clone_under_an_excluded_directory_while_flagging_the_same_clone_outside_it(
        self, tmp_path
    ):
        repo = make_repo(
            tmp_path,
            {
                "src/pricing.py": PRICING,
                "dist/costing.py": COSTING,
            },
        )
        declaration_path = tmp_path / "quality-metrics.yaml"
        declaration_path.write_text(DECLARATION)

        excluded_peer = measure_report(
            repo, declaration_path, "--files", "src/pricing.py"
        )["duplication_candidates"]
        (repo / "src/costing.py").write_text(COSTING)
        included_peer = measure_report(
            repo, declaration_path, "--files", "src/pricing.py"
        )["duplication_candidates"]

        assert excluded_peer == []
        assert {item["other_file"] for item in included_peer} == {"src/costing.py"}


class TestDuplicationBetweenUncommittedFiles:
    def test_should_flag_two_new_uncommitted_files_that_duplicate_each_other(self, tmp_path):
        violations = measure_uncommitted_changes(
            tmp_path,
            {},
            {"src/pricing.py": PRICING, "src/costing.py": COSTING},
        )

        assert {(item["metric"], item["file"]) for item in violations} == {
            ("code_duplication", "src/pricing.py"),
            ("code_duplication", "src/costing.py"),
        }


class TestDuplicationInsideOneFile:
    def test_should_flag_a_function_copied_below_its_original_in_the_same_file(self, tmp_path):
        violations = measure_uncommitted_changes(
            tmp_path,
            {"src/pricing.py": PRICING},
            {"src/pricing.py": PRICING + "\n" + COSTING},
        )

        assert {(item["metric"], item["file"]) for item in violations} == {
            ("code_duplication", "src/pricing.py"),
        }


def range_with_pricing_edited_after_its_commit(tmp_path, later_pricing):
    """A repo whose last commit adds the pricing module, then
    rewrites it uncommitted; returns the repo, the base commit
    and the declaration path."""
    repo, base = make_changed_repo(
        tmp_path, {"src/pricing.py": "x = 1\n"}, {"src/pricing.py": PRICING}, "add pricing",
    )
    (repo / "src/pricing.py").write_text(later_pricing)
    declaration_path = tmp_path / "quality-metrics.yaml"
    declaration_path.write_text(DECLARATION)
    return repo, base, declaration_path


class TestWorkingTreeDifferingFromHeadRef:
    def test_should_judge_the_head_commit_not_a_function_copied_in_after_it(self, tmp_path):
        repo, base, declaration_path = range_with_pricing_edited_after_its_commit(
            tmp_path, PRICING + "\n" + COSTING,
        )

        result = run_measure(repo, declaration_path, "--diff", f"{base}...HEAD")

        assert result.returncode == 0
        assert json.loads(result.stdout)["violations"] == []

    @pytest.mark.parametrize("head_ref", ["main", "HEAD"])
    def test_should_exit_not_measured_naming_the_head_ref_when_a_touched_file_was_edited_after_the_head_commit_and_no_clean_checkout_can_be_made(
        self, tmp_path, monkeypatch, capsys, head_ref
    ):
        repo, base, declaration_path = range_with_pricing_edited_after_its_commit(
            tmp_path, PRICING + "\nlater = 1\n",
        )
        assert reserve(repo, "batch", CAPACITY)["status"] == "reserved"
        monkeypatch.chdir(repo)

        exit_code = load_measure_script().main([
            "--diff", f"{base}...{head_ref}", "--declaration", str(declaration_path),
        ])

        output = capsys.readouterr()
        assert exit_code == 2
        assert output.out == ""
        assert (
            f"src/pricing.py in the working tree differs from {head_ref}; "
            f"check out {head_ref} clean to measure its coverage or duplication"
        ) in output.err
