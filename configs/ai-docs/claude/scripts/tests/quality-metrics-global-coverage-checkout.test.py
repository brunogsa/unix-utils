"""The global coverage collector of a `--diff` range whose head
is the checked-out commit runs on the checkout itself, where the
repo's gitignored install-time files live, as long as the
checkout holds no uncommitted edit or untracked file. It leaves
the checkout as it found it.
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quality_metrics_support import (
    GIT_ENV,
    SCRIPTS_DIR,
    commit_all,
    coverage_run_for,
    head_of,
    install_global_collector,
    make_repo,
)

sys.path.insert(0, str(SCRIPTS_DIR))

INVOICE_REPO_FILES = {
    "invoice.py": "def total(lines):\n    return sum(lines)\n",
    "test_invoice.py": "from invoice import total\n\n\ndef test_sums_lines():\n    assert total([12.5, 7.25]) == 19.75\n",
}

# `tool.py` imports a helper from `vendor/`, which the repo
# ignores, the way an install step fills a gitignored folder.
VENDORED_HELPER_REPO_FILES = {
    ".gitignore": "vendor/\n",
    "tool.py": "from vendor.helper import double\n\n\ndef quadruple(n):\n    return double(double(n))\n",
    "test_tool.py": "from tool import quadruple\n\n\ndef test_quadruples():\n    assert quadruple(3) == 12\n",
}
QUADRUPLE_RETURN_LINE = 5

PYPROJECT_TEXT = (
    '[project]\nname = "invoice-tools"\nversion = "0.1.0"\n'
    'requires-python = "{requires_python}"\ndependencies = []\n'
)


def global_collector_dirs(repo, tmp_path, monkeypatch):
    """The directories the global python collector was handed
    for a range whose head is the checked-out commit."""
    global_calls = []
    install_global_collector(monkeypatch, global_calls, {"invoice.py": {1: 1, 2: 1}})
    coverage_run = coverage_run_for(
        repo, tmp_path, changed_files={"invoice.py": "python"}, head_ref=head_of(repo),
    )
    coverage_run.result_for("python")
    return [Path(call) for call in global_calls]


def checkout_status(repo):
    return subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=all"],
        cwd=repo, env=GIT_ENV, check=True, capture_output=True, text=True,
    ).stdout


class TestCleanCheckoutOfTheHeadRef:
    def test_should_hand_the_global_collector_the_checkout_when_it_holds_no_uncommitted_edit(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, INVOICE_REPO_FILES)

        assert global_collector_dirs(repo, tmp_path, monkeypatch) == [repo]

    def test_should_measure_a_repo_test_that_imports_a_gitignored_helper_installed_in_the_checkout(self, tmp_path):
        repo = make_repo(tmp_path, VENDORED_HELPER_REPO_FILES)
        (repo / "vendor").mkdir()
        (repo / "vendor" / "helper.py").write_text("def double(n):\n    return n * 2\n")
        coverage_run = coverage_run_for(
            repo, tmp_path, changed_files={"tool.py": "python"}, head_ref=head_of(repo),
        )

        result = coverage_run.result_for("python")

        assert result.hits_by_file["tool.py"][QUADRUPLE_RETURN_LINE] > 0


class TestHeadRefExportKept:
    def test_should_hand_the_global_collector_the_export_when_an_untracked_test_file_sits_outside_the_changed_files(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, INVOICE_REPO_FILES)
        (repo / "test_untracked_draft.py").write_text("def broken(:\n")

        (collector_dir,) = global_collector_dirs(repo, tmp_path, monkeypatch)

        assert collector_dir != repo

    def test_should_hand_the_global_collector_the_export_when_a_changed_file_has_an_uncommitted_edit(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, INVOICE_REPO_FILES)
        (repo / "invoice.py").write_text("def total(lines):\n    return round(sum(lines), 2)\n")

        (collector_dir,) = global_collector_dirs(repo, tmp_path, monkeypatch)

        assert collector_dir != repo

    def test_should_hand_the_global_collector_the_export_when_the_head_ref_is_an_older_commit_than_the_checkout(
        self, tmp_path, monkeypatch
    ):
        repo = make_repo(tmp_path, INVOICE_REPO_FILES)
        older_head = head_of(repo)
        (repo / "invoice.py").write_text("def total(lines):\n    return round(sum(lines), 2)\n")
        commit_all(repo, "round the invoice total")
        global_calls = []
        install_global_collector(monkeypatch, global_calls, {"invoice.py": {1: 1, 2: 1}})
        coverage_run = coverage_run_for(
            repo, tmp_path, changed_files={"invoice.py": "python"}, head_ref=older_head,
        )

        coverage_run.result_for("python")

        assert [Path(call) for call in global_calls] != [repo]


class TestCheckoutLeftAsFound:
    def test_should_leave_no_untracked_file_in_a_uv_project_checkout_without_a_lockfile_after_a_python_coverage_run(
        self, tmp_path
    ):
        from quality_metrics.collection import collect_python

        repo = make_repo(tmp_path, {
            **INVOICE_REPO_FILES, "pyproject.toml": PYPROJECT_TEXT.format(requires_python=">=3.9"),
        })

        collect_python(repo)

        assert checkout_status(repo) == ""

    def test_should_leave_a_stale_lockfile_unchanged_in_a_uv_project_checkout_after_a_python_coverage_run(
        self, tmp_path
    ):
        from quality_metrics.collection import collect_python

        repo = make_repo(tmp_path, {
            **INVOICE_REPO_FILES, "pyproject.toml": PYPROJECT_TEXT.format(requires_python=">=3.9"),
        })
        subprocess.run(["uv", "lock", "--quiet"], cwd=repo, check=True, capture_output=True)
        (repo / "pyproject.toml").write_text(PYPROJECT_TEXT.format(requires_python=">=3.10"))
        commit_all(repo, "require a newer python without relocking")

        collect_python(repo)

        assert checkout_status(repo) == ""
